"""Windows named-pipe ownership and activation of an existing window."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
import ctypes
import time
from native import kernel
from process_control import terminate_previous


class SingleInstance(QObject):
    activated = Signal()
    quit_requested = Signal()

    def __init__(self, name, parent=None):
        super().__init__(parent)
        self.name = name
        self.mutex = None
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.receive)

    def notify_existing(self, command=b"show\n"):
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(700):
            return False
        socket.write(command)
        socket.waitForBytesWritten(500)
        if not socket.bytesAvailable() and not socket.waitForReadyRead(1500):
            socket.abort()
            return False
        accepted = bytes(socket.readAll()).strip() == b"ok"
        socket.disconnectFromServer()
        return accepted

    def acquire(self, replace=False, executable=None):
        if replace:
            return self.replace_existing(executable)
        ctypes.set_last_error(0)
        self.mutex = kernel.CreateMutexW(None, False, ("Local\\" + self.name))
        if not self.mutex:
            raise OSError("无法创建应用实例锁")
        if ctypes.get_last_error() == 183:
            self.close()
            for _ in range(4):
                if not self.notify_existing():
                    continue
                return False
            raise RuntimeError("已有轮盘进程无法响应，请在任务管理器中结束 RadialWheel 后重试。")
        if not self.server.listen(self.name):
            self.close()
            raise RuntimeError("无法建立应用通信通道，请重新启动轮盘。")
        return True

    def replace_existing(self, executable):
        guard = kernel.CreateMutexW(None, False, (("Local\\" + self.name) + "-startup"))
        if not guard:
            raise OSError("无法创建启动锁")
        acquired = False
        try:
            acquired = kernel.WaitForSingleObject(guard, 15000) in (0, 128)
            if not acquired:
                raise RuntimeError("轮盘正在重新启动，请稍后重试。")
            if self.notify_existing(b"quit\n"):
                time.sleep(0.4)
            if executable is not None:
                terminate_previous(executable)
            for _ in range(60):
                ctypes.set_last_error(0)
                self.mutex = kernel.CreateMutexW(None, False, ("Local\\" + self.name))
                if not self.mutex:
                    raise OSError("无法创建应用实例锁")
                if ctypes.get_last_error() != 183:
                    if self.server.listen(self.name):
                        return True
                    self.close()
                    raise RuntimeError("无法建立应用通信通道，请重新启动轮盘。")
                self.close()
                time.sleep(0.05)
            raise RuntimeError("旧轮盘进程尚未退出，请稍后重试。")
        finally:
            if acquired:
                kernel.ReleaseMutex(guard)
            kernel.CloseHandle(guard)

    def receive(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.readyRead.connect((lambda s=socket: self.read_command(s)))
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                self.read_command(socket)

    def read_command(self, socket):
        if not socket.canReadLine():
            return None
        command = bytes(socket.readLine()).strip()
        socket.write(b"ok\n")
        socket.waitForBytesWritten(500)
        socket.disconnectFromServer()
        if command == b"show":
            self.activated.emit()
            return None
        if command == b"quit":
            self.quit_requested.emit()
            return None

    def close(self):
        self.server.close()
        if self.mutex:
            kernel.CloseHandle(self.mutex)
            self.mutex = None
            return None
