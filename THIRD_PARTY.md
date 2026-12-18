# Third-party components / Componentes de terceros

Este repositorio **no incluye** código ni binarios de terceros: el instalador los descarga de PyPI
al crear el `.venv` (`requirements.txt`) y el servidor actualiza `yt-dlp` y `deno` en cada arranque.
This repository **does not ship** third-party code or binaries: the installer downloads them from
PyPI when it creates the `.venv`, and the server updates `yt-dlp` and `deno` at every start.

Todas las licencias son compatibles con GPL-3.0-or-later. / All licenses are GPL-3.0-or-later compatible.

| Componente / Component | Licencia / License | Origen / Source |
| --- | --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense | PyPI `yt-dlp` |
| [yt-dlp-ejs](https://github.com/yt-dlp/ejs) (extra `yt-dlp[default]`) | Unlicense AND MIT AND ISC | PyPI `yt-dlp-ejs` |
| [Deno](https://deno.com) (JavaScript runtime used by yt-dlp) | MIT | PyPI `deno` |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | MIT | PyPI `mcp` |
| [Uvicorn](https://www.uvicorn.org) | BSD-3-Clause | PyPI `uvicorn` (dependency of `mcp`) |
| [Starlette](https://www.starlette.io) | BSD-3-Clause | PyPI `starlette` (dependency of `mcp`) |
| [Pydantic](https://docs.pydantic.dev) | MIT | PyPI `pydantic` (dependency of `mcp`) |
| [HTTPX](https://www.python-httpx.org) | BSD-3-Clause | PyPI `httpx` (dependency of `mcp`) |
| [AnyIO](https://github.com/agronholm/anyio) | MIT | PyPI `anyio` (dependency of `mcp`) |
| [Mutagen](https://github.com/quodlibet/mutagen) (extra `yt-dlp[default]`) | GPL-2.0-or-later | PyPI `mutagen` |
| [PyCryptodomex](https://www.pycryptodome.org) (extra `yt-dlp[default]`) | BSD-2-Clause and public domain | PyPI `pycryptodomex` |
| [certifi](https://github.com/certifi/python-certifi) (extra `yt-dlp[default]`) | MPL-2.0 | PyPI `certifi` |
| [Requests](https://requests.readthedocs.io) (extra `yt-dlp[default]`) | Apache-2.0 | PyPI `requests` |
| [websockets](https://websockets.readthedocs.io) (extra `yt-dlp[default]`) | BSD-3-Clause | PyPI `websockets` |
| [Brotli](https://github.com/google/brotli) (extra `yt-dlp[default]`) | MIT | PyPI `brotli` |

Los componentes menores (dependencias indirectas) están bajo licencias MIT, BSD, Apache-2.0, ISC, MPL-2.0 o PSF;
`pip show <paquete>` muestra la de cada uno. / Minor (indirect) dependencies use MIT, BSD, Apache-2.0, ISC,
MPL-2.0 or PSF licenses; `pip show <package>` shows each one.

`assets/icon.svg` es obra original de este proyecto (GPL-3.0-or-later). / is original artwork of this project.

Los datos que descarga el servidor (subtítulos de YouTube) son contenido de terceros y están sujetos a las
condiciones de YouTube y a los derechos de sus autores. / The subtitles it downloads belong to their authors
and are subject to YouTube's terms.
