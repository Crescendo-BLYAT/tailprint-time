# Third-party software and marks

TailPrint Time is licensed under the GNU General Public License, version 3 or later (see `LICENSE`).
It is built with the software below, each under its own license.

## Windows, Linux and macOS apps
| Component | License | Source |
|---|---|---|
| SumatraPDF (Windows installer only, run as a separate program to print) | (A)GPLv3, some parts BSD | https://github.com/sumatrapdfreader/sumatrapdf (version set in `app/packaging/windows/build.ps1`) |
| FastAPI, customtkinter | MIT (customtkinter also CC0) | https://pypi.org/project/fastapi/ , https://pypi.org/project/customtkinter/ |
| Uvicorn, qrcode, psutil | BSD | https://pypi.org/project/uvicorn/ , https://pypi.org/project/qrcode/ , https://pypi.org/project/psutil/ |
| python-multipart, requests | Apache 2.0 | https://pypi.org/project/python-multipart/ , https://pypi.org/project/requests/ |
| Pillow | MIT-CMU | https://pypi.org/project/pillow/ |
| pypdfium2, with Google's PDFium inside (paper saver; front and back sides for two-sided by hand) | Apache 2.0 or BSD | https://pypi.org/project/pypdfium2/ |
| pystray | LGPLv3 | https://pypi.org/project/pystray/ |
| pywin32 (Windows only) | PSF | https://pypi.org/project/pywin32/ |
| Python runtime and PyInstaller bootloader (packaged builds) | PSF; GPL with a bootloader exception | https://www.python.org , https://pyinstaller.org |

## Android app
AndroidX (WorkManager included), Material Components, Kotlin, OkHttp and the QR scanner (ZXing and ZXing Android Embedded) are
under Apache 2.0.

## Names and logos
The PayPal, Ko-fi and Reddit logos belong to their owners. They only mark links to those services and are
not covered by TailPrint Time's license.
