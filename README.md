# Top Iris – add-on de Kodi

Películas y series con pósters y sinopsis de TMDB, fuentes de **Torrentio**, **Peerflix** y **Telegram**,
reproducción de torrents con **Elementum**. Pensado para Kodi 20+ en Android TV. Interfaz en español.

## Estructura
| Ruta | Qué es |
|---|---|
| `plugin.video.topiris/` | El add-on (código propio) |
| `repository.topiris/` | Repositorio Kodi: hace que Top Iris se actualice solo |
| `tools/build_repo.py` | Genera `dist/` (zips + `addons.xml` + `addons.xml.md5`) |
| `.github/workflows/ci.yml` | Comprueba, publica el repositorio en GitHub Pages y crea la release |
| `CHANGELOG.md` | Historial de versiones |

## Instalar en Kodi (una sola vez)
1. **Ajustes → Sistema → Add-ons →** activa *Orígenes desconocidos*.
2. **Ajustes → Explorador de archivos → Añadir fuente →** `https://viddiv72.github.io/TopIris/`
   y llámala `topiris`.
3. **Add-ons → Instalar desde archivo zip → topiris →** `repository.topiris-1.0.0.zip`.
4. **Add-ons → Instalar desde repositorio → Top Iris · Repositorio → Add-ons de vídeo → Top Iris → Instalar.**

Desde ese momento Kodi busca actualizaciones del repositorio y actualiza Top Iris solo
(Ajustes → Sistema → Add-ons → Actualizaciones: *Instalar actualizaciones automáticamente*).
Para forzarlo: Add-ons → Mis add-ons → Repositorios → Top Iris · Repositorio → *Buscar actualizaciones*.

También se puede instalar el `.zip` de cualquier [release](https://github.com/viDDiv72/TopIris/releases),
pero así **no** se actualiza solo: mejor el repositorio.

## Sacar una versión nueva
1. Haz los cambios en `plugin.video.topiris/` y sube `version` en `plugin.video.topiris/addon.xml`
   (Kodi solo actualiza si la versión es mayor).
2. Añade la entrada en `CHANGELOG.md` con un título `## X.Y.Z`.
3. Commit y push a `main`.

La CI hace el resto: comprueba el código, publica el repositorio en GitHub Pages y crea la
release `vX.Y.Z` con los zips y las notas del CHANGELOG. En unos minutos los Kodi con el
repositorio instalado reciben la actualización.

Comprobar en local (necesita Python 3): `python tools/build_repo.py --check`

## Requisitos en el equipo
- **Elementum** para reproducir torrents (Top Iris ofrece instalarlo si falta).
- **Telegram** (opcional): Ajustes → Telegram → Conectar. Cada equipo tiene su propia sesión;
  la librería TDLib se descarga la primera vez (Windows x64 y Android arm/arm64).

## Ajustes principales
- *Fuentes*: Torrentio/Peerflix (URL configurable), peers mínimos, orden, calidades 4K/1080p/720p.
- *Reproducción*: reanudar donde se quedó (preguntar / continuar siempre / desde el principio).
- *Vista*: póster, muro de información, muro o lista.
- *TMDB y extras*: clave propia de TMDB, borrar caché e historial, integración con TMDb Helper.
