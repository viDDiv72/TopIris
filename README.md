# Iris – add-on de Kodi

Películas y series con pósters y sinopsis de TMDB, fuentes de **Torrentio**, **Peerflix** y **Telegram**,
reproducción de torrents con **Elementum**. Pensado para Kodi 20+ en Android TV. Interfaz en español.

## Estructura
| Ruta | Qué es |
|---|---|
| `plugin.video.topiris/` | El add-on (código propio) |
| `repository.topiris/` | Repositorio Kodi Estable: Iris se actualiza solo con las versiones publicadas |
| `repository.topiris.beta/` | Repositorio Kodi Beta: recibe también las betas (equipo de pruebas) |
| `tools/build_repo.py` | Genera `dist/` (zips + `addons.xml` + `addons.xml.md5`) |
| `.github/workflows/ci.yml` | Comprueba, publica el repositorio en GitHub Pages y crea la release |
| `tools/build_catalog.py` + `.github/workflows/catalog.yml` | Caché diaria: comprueba qué títulos tienen enlaces y lo guarda en la rama `catalogo` (Películas, Estrenos, Series). Se puede lanzar a mano en *Actions → Catálogo diario → Run workflow* |
| `CHANGELOG.md` | Historial de versiones |
| `AGENT_SYNC.md` | Coordinación entre agentes: leer antes de tocar nada y anotar los cambios |

## Instalar en Kodi (una sola vez)
1. **Ajustes → Sistema → Add-ons →** activa *Orígenes desconocidos*.
2. **Ajustes → Explorador de archivos → Añadir fuente →** `https://viddiv72.github.io/TopIris/`
   y llámala `topiris`.
3. **Add-ons → Instalar desde archivo zip → topiris →** `repository.topiris-1.0.1.zip`
   (en el PC de pruebas: `repository.topiris.beta-1.0.1.zip`, y en el paso 4 elige el repositorio Beta).
4. **Add-ons → Instalar desde repositorio → Iris · Repositorio → Add-ons de vídeo → Iris → Instalar.**

Desde ese momento Kodi busca actualizaciones del repositorio y actualiza Iris solo
(Ajustes → Sistema → Add-ons → Actualizaciones: *Instalar actualizaciones automáticamente*).
Para forzarlo: Add-ons → Mis add-ons → Repositorios → Iris · Repositorio → *Buscar actualizaciones*.

También se puede instalar el `.zip` de cualquier [release](https://github.com/viDDiv72/TopIris/releases),
pero así **no** se actualiza solo: mejor el repositorio.

## Canales: Beta y Estable
| Canal | Repositorio Kodi | Dirección | Quién lo usa |
|---|---|---|---|
| **Estable** | `repository.topiris` | `https://viddiv72.github.io/TopIris/` | Android TV y el resto de Kodi |
| **Beta** | `repository.topiris.beta` | `https://viddiv72.github.io/TopIris/beta/` | Solo el PC de pruebas |

El canal Beta recibe cada beta **y** cada versión publicada. El Estable solo las publicadas.

## Números de versión
- **Beta:** lleva el número con el que se publicará + `~betaN` → `1.2.1~beta1`, `1.2.1~beta2`, …
  (en GitHub aparece como `v1.2.1-beta1`, marcada como *pre-release*).
- **Publicada:** la misma versión sin `~betaN` → `1.2.1`.
- Siguiente versión: sube el último número → `1.2.2`, `1.2.3` … `1.2.9`.
  Después del 9 sube el del medio y se vuelve a 0 → `1.3.0`, `1.3.1` … `1.3.9`, `1.4.0` …
- De `1.9.9` se pasa a `2.0.0`.

Ejemplo: `1.2.1~beta1` → `1.2.1~beta2` → **`1.2.1`** → `1.2.2~beta1` → **`1.2.2`** → … → **`1.2.9`** → `1.3.0~beta1` → **`1.3.0`**

## Sacar una versión nueva
1. Haz los cambios en `plugin.video.topiris/` y pon el número en `version` de
   `plugin.video.topiris/addon.xml` (beta `X.Y.Z~betaN` o publicada `X.Y.Z`).
2. Añade la entrada en `CHANGELOG.md` con un título `## <versión>` (igual que en addon.xml).
3. Commit y push a `main`.

La CI hace el resto: comprueba el código, publica los dos canales en GitHub Pages y crea la
release con los zips y las notas del CHANGELOG. En unos minutos los Kodi reciben la
actualización según su canal.

Comprobar en local (necesita Python 3): `python tools/build_repo.py --check`

## Requisitos en el equipo
- **Elementum** para reproducir torrents (Iris ofrece instalarlo si falta).
- **Telegram** (opcional): Ajustes → Telegram → Conectar. Cada equipo tiene su propia sesión;
  la librería TDLib se descarga la primera vez (Windows x64 y Android arm/arm64).

## Ajustes principales
- *Fuentes*: Torrentio/Peerflix (URL configurable), peers mínimos, orden, calidades 4K/1080p/720p.
- *Reproducción*: reanudar donde se quedó (preguntar / continuar siempre / desde el principio).
- *Vista*: póster, muro de información, muro o lista.
- *TMDB y extras*: clave propia de TMDB, borrar caché e historial, integración con TMDb Helper.
