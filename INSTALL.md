# Install OneQuestion on a new laptop

**For a quick demo, use [Docker](#2a-docker).** It builds the app without a separate Python or Node.js installation. If Docker is unavailable or you want to edit the code, follow the [native setup](#2b-native-setup). Choose one method.

You need an internet connection for the first install and a browser. The core simulator works offline after setup. All 50 synthetic scenarios, road data and sample reports are included. No API keys, AI models, external database or `.env` file are required.

## 1. Copy and open the project

1. Copy **`OneQuestion-Laptop.zip`** to the new laptop. Alternatively, use a fresh checkout of the project.
2. On Windows, right-click the ZIP, choose **Extract All** and open the extracted **OneQuestion** folder. On macOS or Linux, extract the ZIP and open the same folder.
3. Find the folder containing **`run.py`, `compose.yaml`, `Dockerfile`, `frontend` and `backend`**. Run every command below from this folder. On Windows, click the File Explorer address bar, type `powershell` and press Enter. On macOS or Linux, open a terminal in this folder.

The transfer ZIP starts with a fresh history. Leave `.venv`, `.local`, `.env`, `frontend/node_modules`, `frontend/dist` and `artifacts` on the old machine. They can contain machine-specific files, credentials or saved simulations.

## 2A. Docker

1. Follow the [Docker Desktop instructions for Windows](https://docs.docker.com/desktop/setup/install/windows-install/) or the [Docker Compose installation guide for your OS](https://docs.docker.com/compose/install/). Start Docker Desktop and wait for its Linux engine to be ready. If you already have Docker Engine with Compose on Linux, use that installation.
2. Run these checks. The first command should show a **Server** section, and the second should print a Compose version.

   ```sh
   docker version
   docker compose version
   ```

3. Build and start only the demo service.

   ```sh
   docker compose up -d --build --wait app
   ```

4. When the command finishes, go to [Check the installation](#3-check-the-installation). You can close the terminal. Keep Docker running.

If you also have Python, `python run.py start` is the project's shortcut for the Docker build and readiness check.

## 2B. Native setup

Install [Python 3.15](https://www.python.org/downloads/) and [Node.js 26 with npm](https://nodejs.org/en/download). Choose the specified versions for your operating system. Reopen the terminal after installing them.

**Windows PowerShell**

```powershell
python --version
node --version
npm.cmd --version
```

Expect `Python 3.15.x`, `v26.x.x` and an npm version. If Windows selects another Python, try `py -3.15 --version` and use `py -3.15` in place of `python` below.

```powershell
python run.py setup
python run.py
```

**macOS or Linux**

```sh
python3.15 --version
node --version
npm --version
python3.15 run.py setup
python3.15 run.py
```

The launcher creates `.venv`, installs the locked Python and frontend dependencies and builds the interface. Starting the app initializes SQLite automatically. You do not need to activate the virtual environment. **Keep this terminal open while using the native demo.**

## 3. Check the installation

1. Open [the readiness page](http://127.0.0.1:8017/ready) on the new laptop. Expect `{"ready":true}`.
2. Open [OneQuestion](http://127.0.0.1:8017). Select **Scenarios → Guided demo → S01**. The initial recommendation should be **Lower road**.
3. Under **Decision**, answer **Yes** to the flyover question. The recommendation should change to **Flyover deck**.
4. Return to **Scenarios**. Check that the library contains **50** cases, then choose **Guided demo → S21**. The recommendation should be **First stop**. Both possible stops share a route, so no question is needed.

Try **S08** for the river crossing and **S15** for the hospital gates. The [illustrated walkthrough](README.md#try-two-decisions-in-90-seconds) and [demo script](docs/DEMO.md) explain the other controls.

## 4. Stop and restart

Open a terminal in the same project folder. For native mode, use a second terminal to stop the server.

| Method | Stop | Start again |
| --- | --- | --- |
| Docker | `docker compose stop app` | `docker compose up -d --wait app` |
| Native Windows | `python run.py stop` | `python run.py` |
| Native macOS or Linux | `python3.15 run.py stop` | `python3.15 run.py` |

Docker saves history in a named volume. Native mode saves it in `.local/demo.db`. Stopping preserves both. Stop the current method before switching. After updating the source, repeat the build command in your chosen setup section.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Cannot find `run.py` or the Compose configuration | Check for a second **OneQuestion** folder inside the extracted ZIP. Open the folder that contains both files. |
| Docker cannot connect to the engine | Start Docker Desktop, wait for the engine and run `docker version` again. If Docker cannot run on this laptop, use the native setup. |
| Docker starts but the readiness page fails | Run `docker compose ps app` and `docker compose logs --tail 50 app` in the project folder. Keep any logs private. |
| Python reports a version error or no matching wheel | Check the interpreter version and platform. The native launcher requires Python 3.15 and prebuilt packages. Use the Docker path if a required wheel is unavailable. |
| Node or npm is missing | Reopen the terminal and check `node --version`. Use `npm.cmd --version` in PowerShell. |
| Port 8017 is busy | Check the readiness page first. Stop a previous OneQuestion instance using the matching command above. Leave unrelated processes alone. |
| S01 stays visible but other cases show “Failed to fetch” | Restart the same service, confirm readiness and select **Retry**. Keep the native terminal or Docker engine running. |

For automated tests, see [Develop and verify](README.md#develop-and-verify). The full integration suite is optional for trying the demo. The clean native setup was checked on Windows with Chrome. Native macOS and Linux installation remains unverified.

Use synthetic data only. Keep the service on the local laptop.
