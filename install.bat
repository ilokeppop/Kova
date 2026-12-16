@echo off
rem Build and install Kova from this repository using Cargo.
setlocal
where cargo >nul 2>nul
if errorlevel 1 (
  echo Cargo was not found. Install Rust from https://rustup.rs/ and try again.
  exit /b 1
)
pushd "%~dp0"
cargo install --path . --locked --force
if errorlevel 1 (
  popd
  exit /b 1
)
popd
echo.
echo Installed Kova. Open a new terminal and try: kova --version
