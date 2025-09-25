# app/main.py
from app.application_factory import ApplicationFactory
from app.server_runner import ServerRunner

ApplicationFactory().create_application()

def main() -> None:
    server_runner = ServerRunner()
    server_runner.run_server()

if __name__ == "__main__":
    main()