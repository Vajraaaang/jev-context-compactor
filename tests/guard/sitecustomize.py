"""Fail closed before an offline entry point can open a network socket or launch a process."""

import os
import socket
import sys

PROCESS = {"subprocess.Popen", "os.exec", "os.posix_spawn", "os.spawn", "os.system", "os.fork"}


def network(event, args):
    if event == "socket.__new__":
        return args[1] != socket.AF_UNIX
    return event in {
        "socket.connect",
        "socket.bind",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "socket.getaddrinfo",
        "socket.sendto",
        "socket.getnameinfo",
    }


def guard(event, args):
    sdk = event == "import" and args[0].split(".")[0] in {"typesafe_sdk", "openai"}
    if event in PROCESS or sdk or network(event, args):
        os._exit(91)


if __name__ == "sitecustomize":
    sys.addaudithook(guard)
    sys.stderr.write("offline guard active\n")
