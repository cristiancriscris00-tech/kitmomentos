"""Punto de entrada del motor empaquetado (PyInstaller)."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) > 1 and sys.argv[1] == "mcp":
        from momentsengine.mcp_tools import main_stdio
        main_stdio()
    else:
        from momentsengine.server import main
        main()
