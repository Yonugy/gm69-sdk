"""IPC bridge: gm69d daemon (server) and RemoteScanner (client).

Wire format: newline-delimited JSON over a Unix domain socket.

    request : {"id":1,"method":"set_scan_mode","params":{"mode":"command"}}
    reply   : {"id":1,"result":null}
              {"id":1,"error":{"code":"TimeoutError","message":"..."}}
    event   : {"event":"scan","data":"ABC123","ts":1733112345.12}
              {"event":"status","connected":false}
"""
DEFAULT_SOCKET = "/run/gm69/gm69.sock"
