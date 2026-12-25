# AGENT_SYNC.md — Coordinación de agentes en Iris (repo TopIris)

**Propósito:** que varios agentes (Claude, ChatGPT/Codex y otros) trabajen en este proyecto sin pisarse. **Léelo antes de cada cambio y anota el tuyo.**

El usuario habla en castellano y quiere respuestas en castellano, con lenguaje sencillo.

---

## 1. Reglas de coordinación

0. **Regla del usuario (la primera de todas):** antes de aplicar cualquier cambio (código, ajustes de Kodi, GitHub, versiones), dile al usuario qué vas a cambiar y si se aplica o no, y **espera su visto bueno**. Nada se aplica en silencio. Cada cambio aplicado queda apuntado en este archivo. Mirar registros o comprobar estados no necesita permiso.
1. Antes de editar algo, anota en «Trabajo en curso» (sección 4) qué archivos vas a tocar y con qué agente. Al terminar, pásalo al historial (sección 6) con la versión resultante.
2. Nunca reviertas cambios que no son tuyos. Si algo no encaja, pregunta aquí o al usuario antes.
3. Antes de empezar: `git pull`, `git status` y leer este archivo. Si `git status` muestra cambios que no son tuyos, es que otro agente está trabajando: no los subas ni los borres.
4. Quien sube una versión cambia `version` en `plugin.video.topiris/addon.xml`, añade su entrada en `CHANGELOG.md` (`## X.Y.Z~betaN`) y aquí.
5. **Publicar como estable** (`X.Y.Z` sin beta) solo cuando el usuario lo diga. Las betas también se suben solo con su visto bueno (regla 0).
6. No toques la rama `catalogo` a mano: la escribe GitHub Actions (sección 5).
7. No cambies los ids internos (`plugin.video.topiris`, `repository.topiris`, `repository.topiris.beta`) ni las direcciones de GitHub Pages: si cambian, los Kodi instalados dejan de actualizarse.
8. Si cambias una imagen que Kodi ya tenía (iconos), ponle **otro nombre de archivo**: Kodi guarda las imágenes por ruta y seguiría mostrando la vieja.

---

## 1 bis. LO QUE YA FUNCIONA NO SE TOCA (orden del usuario, 16/12/2026)

**Lo que ya funciona tiene que funcionar siempre.** El usuario no quiere que mejorar una cosa rompa otra que ya iba bien. Vale para todos los agentes.

**Antes de cambiar código**
1. Mira si tu cambio toca algo de la tabla, aunque sea de rebote (los archivos se comparten: `navigator.py`, `service.py` y `playback.py` afectan a casi todo).
2. Si lo toca, **para y pide permiso al usuario**, explicando qué podría dejar de funcionar. Sin su «sí», no se cambia.
3. No limpies, simplifiques ni reescribas código que funciona «de paso». Cambia solo lo necesario.

**Antes de publicar cualquier versión (también las betas)**
1. Pasan todas las pruebas: `python -B -m unittest discover -s tests`. **Está prohibido borrar o aflojar una prueba para que pase.** Desde el 16/12/2026 GitHub también las pasa (`ci.yml`) y, si falla una, no publica nada. No quites ese control.
2. Repite en Kodi, de verdad, lo de la tabla que use los archivos que has tocado, no solo lo nuevo.
3. Cada arreglo lleva su prueba automática siempre que se pueda, para que no vuelva a romperse.
4. Lo que no hayas probado, dilo y apúntalo. No digas que algo funciona sin haberlo visto.

| Bloqueado: tiene que seguir exactamente así | Dónde está | Cuidado con |
|---|---|---|
| **Vistas de cada lista y ventana de enlaces: no se cambian nunca, salvo que el usuario lo pida explícitamente.** Ni proponerlo de paso ni como efecto de otro cambio | `navigator.py` (`finish(view=…)`), `skins/` | Lo vigila `tests/test_vistas.py`: si falla, deshaz tu cambio, no edites la prueba |
| Menú principal, botones «« Anterior» y «Siguiente »», botón atrás | `navigator.py` | El orden y los textos también están aprobados |
| Orden de enlaces: Torrentio, Peerflix, Telegram; 2 por calidad; solo 4K, 1080p y 720p | `navigator._ordered_choices`, `torrent_finder.py` | El orden no cambia tampoco al fallar un enlace |
| Imágenes de géneros y carpetas | `resources/media/` | Si cambia una imagen, nombre de archivo nuevo |
| Favoritos de Kodi con la pulsación larga, y volver bien al salir de ellos | `kodi_favs.py`, `navigator.py`, `service.py` | Propiedades `topiris_*` de la ventana Home |
| Continuar donde se dejó, sin preguntar, y marcas de visto que no se pierden | `resume.py`, `service.py` | `resume.json` y su copia son datos del usuario |
| Telegram (probado por el usuario) | `tg/`, `service.py` | Sus claves no se enseñan en Ajustes |
| AllDebrid (probado por el usuario con su cuenta) | `alldebrid.py`, `navigator._play_magnet` | Primero AllDebrid, luego Elementum. La clave, nunca en el repositorio ni en el registro |
| Buscador por palabras, erratas y títulos de fuera de las listas | `title_search.py`, `navigator._search` | Si el título exacto ya está, no se mira fuera (hace esperar) |
| Si un enlace no arranca, vuelve la lista con «No arrancó» y el cursor en el siguiente | `navigator._choose_until_it_plays`, `playback.py`, `link_memory.py` | **No quitar `playback.kodi_is_free()`**: sin ella Kodi se cierra |
| Si se cancela con Atrás, vuelve la lista en el mismo enlace | `playback.Watcher.wait` | No bajar `CANCEL_WAIT`: una caja lenta parecería cancelar |
| Al saltar el «time out» de Elementum se para y borra la descarga, y vuelve la lista | `elementum_link.stop_download` | Hay que cancelar su ventana **y** borrar el torrent. Nunca borrar los que no metió Iris |
| Al terminar un capítulo se reproduce solo el siguiente; si se para en los créditos, sale la lista | `service.EndWatcher`, `service.play_next`, `next_link.py` | No volver a dejarlo solo en la lista: el usuario lo ha pedido dos veces |
| La ventana del siguiente capítulo pone claramente «Siguiente capítulo · serie 1x05 · elige enlace» | `navigator.pick_and_play` (parámetro `next=1` que pone `service.play_next`) | Pedido por el usuario. Desde TMDb Helper (sin `next`) el título no cambia. Lo vigila `tests/test_vista_lenta.py` |
| Las vistas se ponen igual en todos los aparatos, también en los lentos y al volver atrás | `navigator._set_view` | **No volver a poner la vista nada más mandar la lista**: en la Mibox llegaba a la pantalla anterior y salía muro. Lo vigila `tests/test_vista_lenta.py` |
| Textos y colores: «(vista)»/«(visto)» en verde, «(a medias · quedan N min)» en dorado, «vas por el 2x05» en azul | `navigator._progress_text`, `resume.py` | Aprobados sobre una maqueta. Lo vigila `tests/test_progreso.py` |
| Primera fila «» Continuar: 2x06» al entrar en una serie empezada | `navigator._add_continue` | No usar «▶»: la letra de Kodi no lo tiene y sale un cuadrado |
| Capítulos sin estrenar en gris y con fecha; al pulsarlos no se buscan enlaces | `episodes.py`, `navigator.show_episodes` | Sin fecha en TMDB se tratan como estrenados |
| Aviso a falta de 1 minuto con «Ver ahora» y «Seguir viendo»; si no se toca, el siguiente se pone solo al terminar | `next_notice.py`, `topiris-next.xml`, `service.py` | No sale en películas ni en el último capítulo |
| Al parar un vídeo la lista de detrás queda entera | `list_guard.py`, `navigator._add_item` | Toda fila pasa por `_add_item()`, o recargaría sin motivo. Lo vigila `tests/test_lista_completa.py` |
| Series: primero las novedades ya disponibles en plataformas de España; nunca fechas futuras; después el resto por popularidad | `tools/build_catalog.py` | La disponibilidad regional se confirma con TMDB/JustWatch. Si TMDB falla, conservar la última comprobación válida |
| Al actualizar o desactivar Iris, el servicio se cierra entero, sin que Kodi lo mate | `kodiutil._folder`, `service.close_all` | En el cierre no usar `xbmcaddon.Addon()` (falla con «Unknown addon id»). Lo vigila `tests/test_cierre.py` |
| Si Torrentio o AllDebrid no contestan (cortes de LaLiga), no se hace esperar: 5 s para notarlo, 10 min sin preguntarle, enlaces guardados del título marcados «guardado», y AllDebrid se salta a Elementum | `net_guard.py`, `torrent_finder._query`, `torrent_finder._use_saved`, `alldebrid._call` | Los errores del servidor (500, 429) se siguen reintentando como antes. Lo vigila `tests/test_cortes.py`. Sin probar en un corte real ni con AllDebrid real |
| Series en las listas: 1x01 y, si no tiene, último capítulo emitido y primero de su temporada | `torrent_finder.show_has_links`, `availability.check`, `tools/build_catalog.check` | Un «no» solo se apunta desde el 1x01; un «sí», desde cualquier capítulo. Lo vigila `tests/test_busqueda_136.py` |
| Con torrents ya listos, no se espera a Telegram más de 8 s (sin torrents, hasta 90 s) | `navigator.gather` (`TG_WAIT`, `TG_WAIT_ALONE`) | Si tarda, error «Telegram tarda…» para que la lista no se recuerde y al reabrir salga. Lo vigila `tests/test_busqueda_136.py` |
| El servicio no se para por un fallo en una vuelta y siempre cierra con `close_all` | `service.main` (`try/except` por vuelta, `finally`) | Lo vigilan `tests/test_cierre.py` y `tests/test_busqueda_136.py` |
| Con AllDebrid, los enlaces sin peers solo salen si AllDebrid ya los tiene; lo añadido para preguntar se quita | `alldebrid.keep_cached`, `alldebrid.has`, `navigator.gather` | Nunca borrar de la cuenta lo que no acaba de añadir Iris. Lo vigila `tests/test_alldebrid.py`. Sin probar aún con cuenta real |

Cuando el usuario apruebe algo nuevo y pase a estable, añádelo a esta tabla.

---

## 2. Qué es Iris

Add-on de vídeo para Kodi (antes «Top Iris»; el usuario lo renombró a **Iris** en todas partes menos en GitHub). Hecho desde cero con código propio.

- Catálogo y fichas: TMDB en español.
- Enlaces: **Torrentio**, **Peerflix** (torrents) y **Telegram** (sesión TDLib del usuario).
- Los torrents se reproducen con Elementum. Si el usuario ha vinculado **AllDebrid** (opcional), se prueba primero ahí y, si no lo tiene, sigue Elementum.
- Solo enlaces con peers y calidades 4K, 1080p y 720p. Excepción: con AllDebrid vinculado, los torrents sin peers que AllDebrid ya tiene salen al final de la lista (desde la 1.3.4~beta2 se comprueba antes de enseñarlos).
- De cada fuente y calidad quedan **2 enlaces como máximo** (los de más peers). Cada enlace va por separado, con su fuente delante.
- Menú principal: **Películas, Estrenos, Series, Buscar película o serie**. Los Ajustes (solo Telegram y AllDebrid) están en la pulsación larga.
- Listas de **200 pósters por página**, con flechas «« Anterior» y «Siguiente »» al final.
- Reanudación propia: continúa siempre donde se dejó, sin preguntar. Películas y capítulos vistos quedan marcados. La pantalla «Seguir viendo» (`action=continue`) sigue en el código, pero ningún menú la abre desde la 1.2.3; pulsación larga = Favoritos de Kodi.
- Al volver a entrar en el add-on se empieza siempre por el menú principal.

Dispositivos: Android TV y otros Kodi (canal Estable); este PC con Windows y Kodi 20.1 (canal Beta).

---

## 3. Estructura

| Ruta | Qué es |
|------|--------|
| `plugin.video.topiris/` | El add-on |
| `…/resources/lib/navigator.py` | Menús, listas, ficha de enlaces, rutas (`dispatch`) |
| `…/resources/lib/catalog.py` | Descarga las listas ya comprobadas de GitHub (rama `catalogo`) |
| `…/resources/lib/availability.py` | Comprobación en el momento (solo si no hay lista de GitHub y en búsquedas) |
| `…/resources/lib/title_search.py` | Buscador por palabras (sin Kodi; pruebas en `tests/test_buscador.py`) |
| `…/resources/lib/link_memory.py` | Enlaces del último título (15 min) y cuáles no arrancaron |
| `…/resources/lib/playback.py` | ¿Ha arrancado el vídeo? y espera a que Kodi quede libre |
| `…/resources/lib/torrent_finder.py` | Torrentio/Peerflix: búsqueda, límite 2 por calidad, control de 429 |
| `…/resources/lib/alldebrid.py` | AllDebrid: vinculación por código y enlace directo |
| `…/resources/lib/resume.py` | Puntos de reanudación y marcas de visto (`resume.json` y su copia) |
| `…/resources/lib/kodi_favs.py` | Favoritos de Kodi |
| `…/resources/lib/tg/` | Telegram (TDLib, servidor local 127.0.0.1:38755) |
| `…/resources/lib/keys.py` | Claves TMDB/Telegram **del usuario, públicas a propósito** (decisión suya) |
| `…/service.py` | Servicio: Telegram, reanudación, mira cada 30 min si hay listas nuevas en GitHub |
| `…/resources/skins/Default/1080i/topiris-sources.xml` | Ventana de enlaces (izquierda) con póster y sinopsis (derecha) |
| `…/resources/media/` | Iconos de sección (el principal es `iris_logo2.png` en la raíz del plugin, el fondo `iris_fanart.jpg`; `siguiente.png`, `anterior.png`) |
| `repository.topiris/`, `repository.topiris.beta/` | Repositorios Kodi Estable y Beta |
| `tests/` | Pruebas automáticas sin Kodi (el CI las pasa en cada subida y, si falla una, no publica) |
| `tools/build_repo.py` | Genera los canales del repositorio Kodi (lo usa el CI) |
| `tools/build_catalog.py` | Caché diaria de títulos con enlaces (lo usa `catalog.yml`) |
| `.github/workflows/ci.yml` | Comprueba, publica Pages (Estable y Beta) y crea la release |
| `.github/workflows/catalog.yml` | Caché diaria en la rama `catalogo` |

---

## 4. Trabajo en curso

*(Anota aquí antes de empezar: agente, fecha, archivos y qué haces.)*

**Estado a 20/12/2026:**
- **Estable:** Iris **1.3.6** (release `v1.3.6`). Repositorios `repository.topiris` y `repository.topiris.beta` en 1.0.3.
- **Sin trabajo en curso.** `catalog.yml` 50775965540 está regenerando en segundo plano las listas con el nuevo orden regional de Series.
- **Última beta:** 1.3.6~beta1 (ya es la estable 1.3.6). La siguiente será **1.3.7~beta1**.
- **Sin probar en la 1.3.6:** Telegram tardando de verdad más de 8 s, Android y el catálogo de GitHub regenerado con la nueva comprobación de series.
- **Sin probar con cuenta real ni en un corte real:** lo de AllDebrid cortado de la 1.3.5 (solo pruebas automáticas) y un corte de verdad de LaLiga.
- **Sin probar con cuenta real (el usuario pidió publicarla sin probar, y después pasarla a estable):** la comprobación de AllDebrid de la 1.3.4. En el PC AllDebrid no está vinculado.
- **Cierres de Kodi, vigilar:** Kodi 20.1 se cerró dos veces en las pruebas del 19/12/2026 (una con la 1.3.0 y otra con la beta2), las dos mientras recargaba la lista tras parar un torrent. Lo más probable es que sea la misma doble carga (ver historial de la beta3), pero no está demostrado: Iris repara la lista, no evita la doble carga.
- **Propuesto y sin hacer (puntos 4 a 7 de las mejoras):** comprobar series más allá del 1x01, no esperar tanto a Telegram, (marcar los capítulos sin estrenar ya está en la 1.3.1~beta2).
- **Pendiente de probar por el usuario:** siguiente capítulo automático con Telegram y con AllDebrid; favoritos y sesión de Telegram en la VontarX4 y la Mibox.
- **Fallo visto, sin tocar:** en este PC con Windows no se guarda la copia de la sesión de Telegram al arrancar (`td.binlog`, «Permission denied»). No se ha comprobado en Android.
- **Elementum en este PC (arreglado el 15/12/2026, con OK del usuario):** no arrancaba porque su `.lockfile` apuntaba a un número de proceso que ahora usa Windows. Se renombró a `.lockfile.viejo` (en los datos de Elementum) y al reiniciar Kodi el motor funciona.
- **Bloqueado por el usuario:** todo lo de la tabla de la sección 1 bis. Lo nuevo se prueba antes en beta.
- **En pausa (el usuario dijo «ahora no»):** series turcas con el motor de Alfa, Comet, MediaFusion y TorrentClaw.
- **Sin seguimiento en git, no son de Claude, no subir ni borrar:** `navigator.py` y `screenshot_*.png` en la raíz.

---

## 5. Cosas que hay que saber

**Versiones (regla del usuario)**
- Beta: `X.Y.Z~betaN` (tag `vX.Y.Z-betaN`, pre-release). Publicada: `X.Y.Z` (tag `vX.Y.Z`, latest).
- Las betas usan el número de la siguiente publicada: `1.2.1~beta1`, `~beta2`…, y luego se publica como `1.2.1`.
- Cuando el último número pasa de 9 sube el del medio: 1.2.9 → 1.3.0; 1.9.9 → 2.0.0.

**Canales**
- Estable: `https://viddiv72.github.io/TopIris/`, para el Android TV y el resto de Kodi. Solo versiones publicadas.
- Beta: `https://viddiv72.github.io/TopIris/beta/`, solo para este PC. Recibe todo lo de `main`.

**Caché de GitHub** (`catalog.yml` + `tools/build_catalog.py`)
- Corre cada día (04:17 UTC) y también a mano: *Actions → Catálogo diario → Run workflow*.
- Recorre TMDB (películas, estrenos del último año y series), comprueba Torrentio/Peerflix y guarda `movies.json`, `estrenos.json`, `series.json`, `info.json` y `state.json` en la rama `catalogo`.
- Kodi lee esas listas de `raw.githubusercontent.com/viDDiv72/TopIris/catalogo/`. Al abrir Iris mira `info.json` y, si cambió `updated`, baja las listas (`catalog.check_updates`).
- Es incremental: lo que tiene enlaces se recuerda siempre; lo que no, se vuelve a mirar a los 7 días (al día siguiente si es un estreno).
- Mínimo **800 títulos por lista** (4 páginas). Publica a medias cada 20 minutos.
- La rama se reescribe con un solo commit (no crece).
- Telegram **no** entra en la caché: necesita la sesión del usuario.

**Límites de los servidores**
- Torrentio y Peerflix devuelven **429** si se les pregunta deprisa.
- En la caché de GitHub se va despacio; solo se espera con paciencia a Torrentio (`torrent_finder.PATIENT = {"Torrentio"}`). Peerflix, si se satura, descansa 10 min y lo dudoso se repasa al día siguiente.
- En Kodi, un proveedor saturado descansa 10 minutos.
- Telegram no se usa en comprobaciones masivas (FLOOD_WAIT).

**Pruebas en este PC**
- Python 3.8 en `%LOCALAPPDATA%\Programs\Python\Python38\python.exe`. Desde TopIris: `python -B -m unittest discover -s tests` y `python -B tools/build_repo.py --check`.
- Para abrir una ficha directamente: `action=open_sources&kind=movie&id=…` o `kind=episode&id=…&s=…&e=…` (con `kind=tv` se trata como película y no salen enlaces).
- Kodi JSON-RPC en TCP 127.0.0.1:9090; EventServer UDP 9777 para órdenes («builtins»).
- Si se copian archivos al Kodi a mano, hay que lanzar `UpdateLocalAddons` para que Kodi relea nombre, versión e icono.

**GitHub**
- Si `git push` o `gh` dan 403, quita la variable `GH_TOKEN` (`Remove-Item Env:GH_TOKEN`) y se usará la cuenta del keyring (`viDDiv72`).
- No pongas tokens en archivos, URLs, registros ni mensajes.

---

## 6. Historial (lo último arriba)

- **1.3.6** publicada como estable (Claude, 25/12/2026, pedido por el usuario): mismo código que 1.3.6~beta1. Lo nuevo queda en la tabla de la sección 1 bis. **Sin probar al publicarla:** Telegram tardando más de 8 s en Kodi, Android y el catálogo regenerado.

- **1.3.6~beta1** (Claude, 25/12/2026, aprobado por el usuario: «Sí, haz las tres»): **(1) Series en las listas:** solo se miraba el 1x01; Anatomía de Grey (1x01 sin peers, 21x01, 22x01 y 23x01 con enlaces) y Por trece razones no salían. Nuevo `torrent_finder.show_has_links(imdb, details_of)` (y `last_aired`): 1x01 y, si no, el último capítulo emitido de TMDB y el primero de su temporada (el último puede no estar aún en castellano: Grey 23x06 no, 23x01 sí). Lo usan `availability.check` (con la ficha ya pedida) y `tools/build_catalog.check` (pide `/tv/<id>` solo si el 1x01 falla). Las series «no» se revisan cada 7 días (`RECHECK_NO`), así que el catálogo se pone al día en una semana. En una muestra de 80 series ocultas, 4 recuperan enlaces (≈5 %, unas 200 de 4.502). `navigator.sources_screen`: un «sí» de cualquier capítulo se apunta en disponibilidad; un «no» solo desde el 1x01. **(2) Telegram:** `gather()` esperaba a Telegram hasta 90 s aunque los torrents estuvieran en 1 s; medido en el PC, casi siempre < 1 s pero las búsquedas nuevas tardaron 13 s y 25 s. Ahora `TG_WAIT` = 8 s desde el principio si hay torrents con peers (`TG_WAIT_ALONE` = 90 s si no hay); si tarda, error «Telegram tarda: vuelve a abrir el título para ver sus enlaces» (así `link_memory` no guarda la lista y al reabrir se busca de nuevo, ya rápido). **(3) Servicio:** el bucle de `service.main` hace cada vuelta en `try/except` (registra «Servicio: error en una vuelta») y el cierre `close_all` va en `finally`; el arranque de Telegram (`ENGINE.boot`) también protegido. Nuevo `tests/test_busqueda_136.py` (14 pruebas), 136 en total. **Probado en el Kodi del PC:** 6 capítulos (Breaking Bad, The Last of Us, Pacificador y Silo) con torrents y Telegram como antes; reproducción de Telegram con marca de visto guardada; un torrent que no arrancó volvió a la lista con «No arrancó»; apagar y encender Iris limpio. Con datos reales, `availability.check` da sí para Anatomía de Grey y Por trece razones. **Sin probar:** que Telegram tarde de verdad más de 8 s en Kodi (no se pudo provocar; solo prueba automática), Android, el catálogo de GitHub regenerado.

- **1.3.5** publicada como estable (Claude, 25/12/2026, pedido por el usuario): mismo código que 1.3.5~beta1. Lo nuevo queda en la tabla de la sección 1 bis. **Sin probar al publicarla:** AllDebrid cortado con cuenta real, un corte real de LaLiga y Android.

- **1.3.5~beta1** (Claude, 25/12/2026, aprobado por el usuario: «haz la 1 y 2»): en España, los días de partido de LaLiga las compañías cortan direcciones de Cloudflare (sábados y domingos tarde y noche, comprobado en prensa de diciembre de 2026). Torrentio y AllDebrid van por Cloudflare; Peerflix, Telegram, TMDB y GitHub no. Simulado en el PC, Torrentio cortado hacía esperar 24 s (2 intentos de 12 s) en cada ficha. **Cambios:** nuevo `net_guard.py`: antes de cada consulta se comprueba que se puede conectar (5 s como mucho; si conectó hace menos de 1 min no se repite) y, si no, el servicio queda marcado 10 min en la propiedad Home `topiris_down_<nombre>` (compartida entre pantallas). `torrent_finder`: `_get_json` lanza `Unreachable`; en `_query` un fallo de conexión (`_cut`) no se reintenta y marca el proveedor; los errores del servidor (500, 429) se reintentan como antes; `_quick_streams` respeta la marca. `_use_saved` guarda en `saved_links.json` lo que da cada proveedor por título (7 días, 100 títulos, 25 enlaces por proveedor, 5 trackers) y, si un proveedor no contesta, añade sus enlaces guardados con `saved=True` (etiqueta «guardado» en `navigator._torrent_label`) y el aviso dice «Torrentio no responde (enlaces guardados)». `alldebrid._call`: si está marcado o no conecta, falla al momento y se sigue con Elementum; un fallo de red lo marca. `alldebrid.keep_cached`: cualquier excepción inesperada solo oculta ese enlace. Nuevo `tests/test_cortes.py` (12 pruebas), 122 en total. **Probado en el Kodi del PC** con Torrentio apuntando a una IP que no contesta: Megalodon 2 en 5 s con los de Peerflix; Breaking Bad 1x05 sin esperar a Torrentio, con su enlace guardado marcado y el aviso; ese enlace guardado arrancó con Elementum. Sin corte, todo igual (mismos enlaces). **Sin probar:** AllDebrid cortado con cuenta real (solo pruebas automáticas), un corte real de LaLiga, Android.

- **1.3.4** publicada como estable (Claude, 22/12/2026, pedido por el usuario): mismo código que 1.3.4~beta2 (incluye la beta1). Lo nuevo queda en la tabla de la sección 1 bis. **Sin probar al publicarla:** la comprobación de AllDebrid con cuenta real, una actualización real desde el repositorio y Android. La actualización de 1.3.3 a 1.3.4 la para todavía el código viejo, así que esa vez aún podría cerrarse Kodi.

- **1.3.4~beta2** (Claude, 22/12/2026, aprobado por el usuario, que eligió «comprobarlos antes» y pidió **publicarla sin probar**): con Megalodon 2 los enlaces «sin peers · AllDebrid» fallaban siempre, porque AllDebrid no los tenía y Iris no lo sabía hasta pulsarlos. Ahora `navigator.gather()` llama a `alldebrid.keep_cached()`: pregunta por los sin peers (4 a la vez, 10 s como máximo; si no contesta a tiempo no se enseñan) con `alldebrid.has()`, que los añade a la cuenta, mira `ready` y, en series, que `pick_file()` encuentre el capítulo, y luego los quita con `_drop_own()` solo si los acaba de añadir Iris (`uploadDate` < 5 min). `_wait_ready()` usa ahora `_drop_own()` (mismo comportamiento). 4 pruebas nuevas en `tests/test_alldebrid.py`, 110 en total. Probado en el Kodi del PC **sin AllDebrid**: mismos enlaces que antes. **Sin probar:** con una cuenta de AllDebrid real (cuánto tarda la lista, que no quede nada en la cuenta, que los que salen arranquen), Android.

- **1.3.4~beta1** (Claude, 22/12/2026, aprobado por el usuario, toca el cierre de Telegram): el usuario vio otra vez cerrarse Kodi en Android al actualizarse Iris, en dos casas. **Causa** (reproducida 6 de 6 en el PC apagando y encendiendo Iris, que para el servicio como una actualización): al parar el servicio, `ENGINE.shutdown()` → `_save_backup()` → `kodiutil.profile_path()` → `xbmcaddon.Addon()` falla con «Unknown addon id» porque Kodi ya no reconoce el add-on; la excepción cortaba `main()` y `server.stop()` no se hacía, el hilo del servidor seguía vivo y Kodi mataba el servicio a los 5 s («script didn't stop in 5 seconds - let's kill it»). **Arreglo:** `kodiutil._folder()` apunta las carpetas la primera vez (el servicio lo hace al arrancar) y, si `Addon()` falla, usa `special://profile/addon_data/plugin.video.topiris/` o `special://home/addons/plugin.video.topiris/`; `service.close_all()` hace cada paso del cierre aunque falle otro. No usar `xbmcaddon.Addon()` en el cierre. Nuevo `tests/test_cierre.py` (4 pruebas), 106 en total. Probado en el Kodi del PC: 6 cierres sin «kill it», sin errores, copia de Telegram guardada y Telegram listo al volver a arrancar; salir de Kodi limpio; menús, vistas, enlaces y reproducción igual. **Ojo:** la actualización a esta versión la para todavía el código viejo, así que esa vez aún puede fallar; desde la siguiente ya no. **Sin probar:** actualización de verdad desde el repositorio, Android (VontarX4, Mibox).

- **1.3.3 publicada como estable** (Codex, 20/12/2026, pedido expreso del usuario): incluye `1.3.3~beta1`. Telegram conserva la copia anterior de la sesión hasta terminar la nueva, recupera intercambios interrumpidos y protege entre hilos el registro de vídeos temporales. El catálogo pone delante las series de los últimos 12 meses que ya están disponibles en plataformas de España, excluye fechas futuras y conserva después el resto por popularidad. No cambia la reproducción, las fuentes ni las vistas. Validación local previa: **102 pruebas pasan**, `tools/build_repo.py --check` correcto, paquete estable 1.3.3 generado sin repositorio Beta y consulta real de TMDB con 20 resultados regionales válidos. Instalada la candidata en Kodi 20.1 del PC: detecta Iris 1.3.3, Telegram llega a `authorizationStateReady`, abre el menú, carga 3.957 películas, 800 estrenos y 1.218 series y Kodi cierra sin quedar ningún proceso. Commit funcional `2313480`; CI 50775614033 completado correctamente: pruebas, Pages y release estable [`v1.3.3`](https://github.com/viDDiv72/TopIris/releases/tag/v1.3.3), con `plugin.video.topiris-1.3.3.zip` y sin repositorio Beta en el índice estable. `catalog.yml` 50775965540 lanzado y en ejecución para actualizar las listas sin tocar a mano la rama `catalogo`. Archivos: `tg/engine.py`, `navigator.py` activo (solo texto descriptivo), `tools/build_catalog.py`, pruebas, `addon.xml`, `CHANGELOG.md` y `AGENT_SYNC.md`. **Pendiente:** prueba visual del nuevo orden cuando el catálogo termine.

- **1.3.3~beta1: Series disponibles en España, aplicada localmente y no publicada** (Codex, 20/12/2026, aprobada por el usuario): `tools/build_catalog.py` obtiene de TMDB/JustWatch las series disponibles actualmente en España mediante suscripción, gratis o con anuncios; descarta estrenos futuros y pone delante las disponibles del último año, de más nueva a más antigua. Las restantes siguen después por popularidad, sin eliminar títulos ni cambiar reproducción, fuentes o vistas. La ejecución diaria vuelve a confirmar las series recientes guardadas y quita la marca regional si dejan de estar disponibles; si TMDB falla conserva la última comprobación válida. Texto descriptivo actualizado en `resources/lib/navigator.py`. Cuatro pruebas añadidas a `tests/test_catalogo.py`: orden, disponibilidad española, exclusión de fechas futuras y conservación del último dato ante fallos de TMDB. Validación: **102 pruebas pasan**, `tools/build_repo.py --check` reconoce 1.3.3~beta1 y una consulta real a TMDB devolvió 20 series disponibles en España con fechas no futuras. **Pendiente:** generación completa del catálogo y prueba visual en Kodi. Sin commit, push ni publicación.

- **1.3.3~beta1 preparada localmente, no publicada** (Codex, 20/12/2026, aprobada por el usuario): dos refuerzos preventivos en `tg/engine.py`. (1) La copia anterior de la sesión de Telegram se conserva hasta que la nueva está completa; si Kodi o el aparato se apagan durante el cambio de carpetas, al arrancar se recupera `.new` o `.old`, la que siga siendo válida. (2) `streamed` queda protegido con un bloqueo y la limpieza trabaja sobre una instantánea, para que una descarga que empiece al mismo tiempo no se pierda sin borrar. Al desconectar Telegram también se eliminan las copias temporales. Tres pruebas nuevas en `tests/test_telegram_lifecycle.py`: falta de espacio conserva la copia anterior, recuperación de intercambio interrumpido y descarga concurrente. Validación: **98 pruebas pasan** y `tools/build_repo.py --check` reconoce 1.3.3~beta1. No toca `service.py`, ListGuard, vistas ni reproducción. **Pendiente antes de publicar:** prueba real en Kodi/Telegram y permiso expreso del usuario para push de la beta.

- **1.3.2 confirmada en Android** (usuario, 20/12/2026): después de probar arranque, actualización y uso de Iris, Kodi no se ha vuelto a cerrar y todo funciona bien.

- **1.3.2 publicada como estable** (Codex, 20/12/2026, pedido expreso del usuario): corrige cierres posibles de Kodi en Android durante el arranque, la actualización o la entrada en Iris. **Causa concreta:** `tg/engine.py` copiaba la base de datos activa de TDLib y toda la caché `telegram/files` mientras TDLib seguía funcionando; además, el hilo de arranque podía quedar vivo al cerrar el servicio y `tg/tdclient.py` destruía el cliente nativo aunque el hilo lector no hubiese terminado. **Arreglo:** el arranque de TDLib se puede cancelar y esperar; el cliente nativo solo se destruye cuando termina el lector; la copia se hace después de parar TDLib, guarda solo `db` y `authorized.flag`, y elimina copias antiguas de `files`. Otro agente sustituyó accidentalmente el `navigator.py` activo por el archivo antiguo sin seguimiento de la raíz; se restauró exactamente el de la estable 1.3.1 y no forma parte del diff publicado. Validación: 95 pruebas pasan, incluidas las 5 nuevas de `tests/test_telegram_lifecycle.py`; construcción y ZIP estable correctos y sin repositorio beta; probado en Kodi 20.1 del PC con los archivos candidatos: arranca, entra en Iris, carga el menú y cierra normalmente. **No cambia** catálogos, listas, vistas ni reproducción. **Pendiente:** confirmar en Android el arranque, la actualización, la entrada en Iris y Telegram.

- **1.3.1** publicada como estable (Claude, 19/12/2026, pedido por el usuario): mismo código que 1.3.1~beta3. Lo nuevo queda en la tabla de la sección 1 bis. **Sin probar al publicarla:** Telegram y AllDebrid con esta versión, la VontarX4 y la Mibox.

- **1.3.1~beta3** (Claude, 19/12/2026, aprobado por el usuario): lista vacía o a medias al parar un torrent. **Causa** (vista con el registro detallado de Kodi): al parar, Kodi carga la lista de detrás al volver del vídeo y otra vez unas décimas después; si las dos cargas se pisan, quedan menos filas (0, 1, 2, 3 o 7 en vez de 6). Iris no pide ninguna de las dos; con un vídeo local no se vio el fallo. **Arreglo:** `navigator._add_item()` cuenta las filas, `finish()` las apunta en la propiedad `topiris_list` y `list_guard.ListGuard` (lo lanza `service.py` al parar cualquier vídeo) compara con `Container.NumItems` cuando no hay menús ni cargas en marcha; si no cuadra 3 veces seguidas pide `Container.Refresh` (máximo 3). Toda fila nueva tiene que pasar por `_add_item()`, nunca por `xbmcplugin.addDirectoryItem` directo, o recargaría sin motivo. Nuevo `tests/test_lista_completa.py` (6 pruebas). Probado en el Kodi del PC con torrents reales: 50 paradas (28 en temporadas, 8 en capítulos, 14 en los créditos con el menú del siguiente encima), 11 listas incompletas, todas arregladas solas y ningún cierre. **Sin probar:** Telegram, AllDebrid, la VontarX4 y la Mibox.

- **1.3.1~beta2** (Claude, 19/12/2026, aprobado por el usuario sobre una maqueta con colores): (1) `navigator._progress_text()`: «(vista)»/«(visto)» en limegreen y «(a medias · quedan N min)» en gold, en películas y capítulos. (2) Listas de series: «vas por el 2x05» en FF00BFFF (`resume.last_episode()`: manda lo último reproducido; lo marcado a mano, campo `manual`, solo cuenta si va más adelante). (3) `navigator._add_continue()`: primera fila de las temporadas; usa «»» porque la letra de Kodi no tiene «▶» (sale un cuadrado). (4) `episodes.py`: capítulos con fecha futura en FFA0A0A0, acción `unaired` (solo avisa); `service.play_next` también avisa en vez de buscar. Sin fecha en TMDB se tratan como estrenados. (5) `next_notice.py` y ventana nueva `topiris-next.xml` (apuntada en `tests/test_vistas.py`; la de enlaces no cambia): a falta de 60 s, «Ver ahora» para el vídeo, lo deja visto y lanza el siguiente con `auto=1`; «Seguir viendo» o Atrás lo cierra; si no se toca se cierra solo. No sale en películas, en el último capítulo, si el siguiente no se ha estrenado ni con otro menú abierto. Nuevo `tests/test_progreso.py` (18 pruebas). Probado en el Kodi del PC con torrents reales: aviso sin tocar (1x02→1x03 solo), «Ver ahora» (1x03→1x04), «Seguir viendo», pausa con el aviso abierto, parar en los créditos (sale la lista), cancelar con Atrás, favorito de temporada, marcar y desmarcar, menú de pulsación larga y vistas. En el muro de capítulos los nombres largos cortan el texto; entero sale a la izquierda. **Sin probar:** Telegram, AllDebrid, la VontarX4 y la Mibox.

- **1.3.1~beta1** (Claude, 19/12/2026, pedido por el usuario): (1) en la Mibox, al volver atrás desde los capítulos, las temporadas salían en muro; en la VontarX4 y el PC no. Mismo Kodi, Iris e idioma en todos. Causa: `finish()` mandaba `Container.SetViewMode` justo tras `endOfDirectory`; en una caja lenta Kodi aún enseñaba la pantalla anterior y la orden se perdía. Nuevo `navigator._set_view()`: espera hasta 5 s a que `Container.FolderPath` sea esta carpeta (`Ctx.path`) y no haya rueda de carga, pone la vista y comprueba con `Control.IsVisible(id)`; hasta 3 intentos. Si Kodi no enseña la carpeta en 5 s, la pone igual que antes. No cambia qué vista lleva cada pantalla (`tests/test_vistas.py` pasa sin tocarla). (2) La ventana del siguiente capítulo pone «[B]Siguiente capítulo[/B] · serie 1x05 · elige enlace»: `service.play_next` añade `next=1` y `pick_and_play` cambia el título; desde TMDb Helper no cambia. Pulsación larga: el código es igual en todos los aparatos (en listas sale el «Añadir a favoritos» de Kodi; en la ventana de enlaces, el de Iris). Nuevo `tests/test_vista_lenta.py` (falla con el código anterior). Probado en el Kodi del PC: vistas de menú, Películas, Por año, Por género, Géneros, Estrenos, temporadas y capítulos, y volver atrás dos veces; título de la ventana con `next=1`; 1x04 real hasta el final → 1x05 solo. **Sin probar:** la Mibox y la VontarX4.

- **Vistas bloqueadas** (Claude, 16/12/2026, pedido por el usuario): «las vistas tampoco tienen que cambiar, a no ser que lo pida explícitamente». Norma en la sección 1 bis y nueva prueba `tests/test_vistas.py`, que impide publicar si cambia alguna. No cambia el add-on, así que no lleva versión.
- **Control en GitHub** (Claude, 16/12/2026, aprobado por el usuario): `ci.yml` pasa las pruebas de `tests/` antes de generar y publicar el repositorio. No cambia el add-on, así que no lleva versión.
- **1.3.0** publicada como estable (Claude, 16/12/2026, pedido por el usuario): igual que 1.3.0~beta3. Nueva sección 1 bis (lo que funciona no se toca) y archivos `AGENTS.md` y `CLAUDE.md`, que mandan leer este.
- **1.3.0~beta3** (Claude, 16/12/2026, pedido por el usuario): (1) `elementum_link.stop_download()`: el script de Elementum se rinde al doble de `buffer_timeout` (120 s) pero su motor sigue descargando con su ventana de carga abierta. Ahora, si el enlace no llega a verse, Iris pulsa «Cancelar» en esa ventana (`SendClick(10101,10)`, imprescindible: con solo borrar el torrent la ventana se queda) y borra el torrent por la API (`/torrents/delete/<hash>?files=true`). Solo borra los que metió Iris (`elementum_torrents.json`). `MAX_WAIT` pasa a 900 s. (2) Siguiente capítulo: antes solo abría la lista; ahora, si el vídeo llega solo al final (`service.EndWatcher`), `pick` con `auto=1` reproduce el enlace más parecido (`next_link.py`); si lo para el usuario en los créditos, sale la lista como antes. `kodi_is_free()` (antes `_kodi_is_free`) también se usa aquí: no quitar. Nuevo `tests/test_siguiente.py`. Probado en el Kodi del PC con torrents reales: atasco (pausando el torrent), reintento del mismo enlace, 1x02→1x03→1x04 solos, parar en los créditos y cancelar. **Sin probar:** siguiente capítulo con Telegram y AllDebrid, la VontarX4 y la Mibox.
- **1.3.0~beta2** (Claude, 16/12/2026, aprobado por el usuario): al cancelar con Atrás mientras carga, vuelve la lista con el cursor en el mismo enlace y sin marca. `playback.Watcher.wait()`: si la rueda de espera ha salido y lleva `CANCEL_WAIT` (3 s) cerrada, sin vídeo ni avisos, `cancelled = True`; `navigator._choose_until_it_plays` lo distingue del fallo. Nuevo `tests/test_cancelar.py`. Probado en el Kodi del PC: cancelar (vuelve unos 8-9 s después, porque Kodi tarda 5 s en cortar Elementum), cancelar y elegir otro torrent real (se ve), vídeo roto y vídeo que tarda 16 s en abrir (simulados). Límite de Elementum: si tras cancelar se elige enseguida el mismo enlace, lo rechaza una vez y sale «No arrancó». **Sin probar:** Telegram, AllDebrid, la VontarX4 y la Mibox.
- **1.3.0~beta1** (Claude, 15/12/2026, aprobado por el usuario): (1) buscador por palabras, sin importar guiones, signos ni «2»/«II»/«dos», con erratas si no sale nada (`title_search.py`). (2) Lo que no está en las listas se busca en TMDB y sale si tiene enlaces; si el título exacto ya está en la lista, no se mira fuera (para no hacer esperar). (3) Si un enlace no arranca vuelve la misma lista, marcado «No arrancó» y con el cursor en el siguiente; el orden no cambia (`navigator._choose_until_it_plays`, `link_memory.py`, `playback.py`). Elementum avisa del fallo con `resolution_token` (visto en la 0.1.120; con versiones que no lo admitan solo se recuerda la lista). **No quitar la espera de `playback._kodi_is_free()`:** sin ella Kodi se cierra («two concurrent busydialogs»). (4) Título «Series · …» en año y género. Otros archivos: `elementum_link.py`, `sources_window.py`, `torrent_finder.py` (`few_titles()`), `tests/test_buscador.py`. Probado en el Kodi del PC: fallos reales de Elementum, y vídeo roto y vídeo bueno con un servidor simulado. Con torrents reales (15 y 16/12/2026): un enlace que no arranca vuelve a la lista al minuto, otro arrancó en 8 s, y parar el vídeo y reabrir la lista recordada van bien. **Corregido en la beta2:** si se cancelaba con Atrás mientras cargaba, la lista no volvía (Kodi corta el script de Elementum y no llega el aviso `failed`; `Watcher.wait()` esperaba hasta 300 s). **Sin probar:** Telegram, AllDebrid, la VontarX4 y la Mibox.
- **1.2.9** publicada como estable (Claude, 15/12/2026, pedido por el usuario): igual que 1.2.9~beta1.
- **1.2.9~beta1** (Claude, 15/12/2026, pedido por el usuario): imágenes propias, hechas por el usuario, para cinco géneros de Películas: Suspense (`53.png`), Romance (`10749.png`), Historia (`36.png`), Música (`10402.png`) y Película de TV (`10770.png`), en `resources/media/genres/`, 512 × 512 con fondo transparente. No cambia el código. Ya no queda ningún género de Películas ni de Series con el icono genérico. Comprobado en pantalla en el Kodi del PC.
- **1.2.8** publicada como estable (Claude, 15/12/2026, pedido por el usuario): igual que 1.2.8~beta2. AllDebrid probado solo con un servidor simulado; falta la prueba con la cuenta real.
- **1.2.8~beta2** (Claude, 15/12/2026, pedido por el usuario): fuera la categoría «Reproducción» de Ajustes (`resume_mode` y `clear_progress`); `resume.start_for()` sustituye a `ask_start()` y continúa siempre donde se dejó. La marca de visto ya no se pierde al volver a ver algo; `service.py` decide el siguiente capítulo por la posición real, no por la marca. Archivos: `resume.py`, `navigator.py`, `service.py`, `settings.xml`, `tests/test_iris.py`. Probado en Kodi del PC.
- **1.2.8~beta1** (Claude, 15/12/2026, aprobado por el usuario): AllDebrid opcional. Nuevo `resources/lib/alldebrid.py` (vinculación por código PIN; la clave se guarda en `alldebrid.json` de los datos del add-on, nunca en el repositorio ni en el registro). `navigator.py` (`_play_magnet`: AllDebrid primero, Elementum después), `torrent_finder.find(with_dead=…)` (torrents sin peers al final, solo si está vinculado; `has_links()` no cambia), `service.py` (reconoce el enlace directo por la propiedad `topiris_direct`), `settings.xml` (categoría AllDebrid) y `tests/test_alldebrid.py`. Si AllDebrid no tiene el torrent, se quita de la cuenta solo lo recién añadido. Probado en Kodi del PC con un servidor simulado; **falta probar con la cuenta real del usuario**.
- **Catálogo: Estrenos por fecha de España** (Claude, 15/12/2026, aprobado por el usuario): `tools/build_catalog.py` ordena Estrenos por la última llegada a España (primera vez en cines o primera vez en plataformas, lo más reciente), guarda esa fecha en `state.json` (`es`) y busca también los estrenos españoles. Sin reposiciones (máx. 2 años). Películas y Series no cambian de orden. No lleva versión: va en la rama `catalogo`. Pruebas: `tests/test_catalogo.py`.
- **1.2.7** publicada como estable (Claude, 15/12/2026): el usuario confirmó en el PC que los favoritos funcionan. Pendiente comprobarlo en la VontarX4 y la Mibox.
- **1.2.7~beta1** (Claude, 15/12/2026, pedido por el usuario): corrige los favoritos, que en la 1.2.6 seguían fallando. Causa 1: el menú de Kodi guarda la ruta sin `fav=1` y `_came_from_outside()` la mandaba al menú principal; ahora se reconoce con `kodi_favs.has_params()` (carpetas) y las fichas de película/capítulo se abren con `action=open_sources`. Causa 2: `WatchedEpisodes=0` en una temporada hace que Kodi recorra sus capítulos al abrir el menú contextual; **no volver a poner `WatchedEpisodes` a 0 ni `UnWatchedEpisodes`**. Probado en el Kodi del PC con favoritos reales. Archivos: `resources/lib/navigator.py`, `resources/lib/kodi_favs.py`, `tests/test_iris.py`. **Pendiente: prueba del usuario y de las cajas antes de publicar estable.**
- **1.2.6** publicada como estable (Claude, 15/12/2026, pedido por el usuario): incluye las betas 1.2.6~beta1 a beta5. Archivos: `plugin.video.topiris/addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: comprobar en la VontarX4 y la Mibox** (copia de Telegram, favoritos por temporada).
- **1.2.6~beta5** (Claude, 15/12/2026, aprobado por el usuario): favoritos. (1) Pulsación larga en la ficha pregunta antes de añadir. (2) Favorito de película abre la ficha de enlaces (ruta `movie_open`) en vez de volver al menú principal. (3) Favorito de temporada: desde la lista de temporadas (menú contextual) y desde la ficha de un episodio. Archivos: `resources/lib/navigator.py`, `addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: probar en la caja.**
- **Pruebas automáticas** (Claude, 12/12/2026, pedido por el usuario): `tests/test_iris.py`, 12 pruebas sin Kodi (filtrado por calidad, peers, enlaces sin infoHash, deduplicación entre proveedores, orden, reanudación y copia de seguridad). Ejecutar desde TopIris: `python -m unittest discover -s tests -v`. No cambian el add-on, así que no llevan versión.
- **1.2.6~beta4** (Claude, 12/12/2026, aprobado por el usuario): los torrents repetidos entre Torrentio y Peerflix (mismo infoHash) salen una sola vez. Cambio en `torrent_finder.find()`. Probado con una simulación (dos proveedores, un torrent repetido). Archivos: `resources/lib/torrent_finder.py`, `addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: probar en Kodi.**
- **1.2.6~beta3** (Claude, 12/12/2026, aprobado por el usuario): «Conectar Telegram» solo visible sin conexión; «Desconectar» solo con conexión. Ajuste oculto `tg_connected` que escribe `service.py`. Archivos: `service.py`, `resources/settings.xml`, `addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: probar en Kodi.**
- **1.2.6~beta2** (Claude, 12/12/2026, aprobado por el usuario): Ajustes → Telegram muestra «Estado de Telegram» (activado / sesión guardada / conectando / error). Lo escribe `service.py` en `tg_status` cada vez que cambia. Archivos: `service.py`, `resources/settings.xml`, `addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: probar en Kodi.**
- **1.2.6~beta1** (Claude, 12/12/2026, aprobado por el usuario): copia de seguridad de la sesión de Telegram (`telegram_backup`) con restauración al arrancar, copia de `resume.json` (`resume_backup.json`) y registro de diagnóstico. Sin claves visibles en Ajustes. Causa observada en la VontarX4: la sesión de Telegram se perdió con la actualización a 1.2.5 (carpeta `telegram/db` recreada a las 23:38, pidió teléfono y código). Archivos: `tg/engine.py`, `resume.py`, `navigator.py` (usa `resume._all()` y `resume._write()`), `addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: probar en la VontarX4 y la Mibox.**
- **1.2.5** publicada como estable (Claude, 11/12/2026, pedido por el usuario): incluye las betas 1.2.5~beta1 a beta4. «Todas» en Películas y Series en Lista, confirmado en Kodi por el usuario. Archivos: `plugin.video.topiris/addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`.
- **1.2.5~beta4** (Claude, 11/12/2026, pedido por el usuario): «Todas» en Películas y en Series pasa a Lista (`VIEW_LIST`). Estrenos y el resto de vistas no cambian. Archivos: `plugin.video.topiris/resources/lib/navigator.py`, `plugin.video.topiris/addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Pendiente: probar en Kodi local.**
- **1.2.5~beta3** (Claude, 11/12/2026, aprobado por el usuario): «Por año» y «Por género» pasan a Muro de iconos (`VIEW_ICON_WALL`) en Películas y Series. El resto de vistas no cambia: Lista ampliada en catálogos, géneros, búsqueda, listas en vivo y «Seguir viendo»; Muro de información en episodios. Archivos: `plugin.video.topiris/resources/lib/navigator.py`, `plugin.video.topiris/addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. Commit y push hechos (fbc7bec). **Pendiente: probar en Kodi local** (comprobar Por año y Por género en muro de iconos en Películas y Series).
- **1.2.5~beta2** (Claude, 11/12/2026, aprobado por el usuario; confirmado de nuevo en el chat el 11/12): todas las secciones de Películas, Series y Estrenos pasan a Lista ampliada fija (`VIEW_BIG_LIST`), incluidos los submenús «Por año» y «Por género» y las listas de género, búsqueda, listas en vivo y «Seguir viendo». Los episodios no cambian (muro de información). Archivos: `plugin.video.topiris/resources/lib/navigator.py`, `plugin.video.topiris/addon.xml`, `CHANGELOG.md`, `AGENT_SYNC.md`. **Probado en Kodi local:** archivos de beta2 copiados al add-on de este PC, `navigator.py` ya usa `VIEW_BIG_LIST` en todas las secciones en alcance y los episodios siguen en `VIEW_INFO_WALL`. Commit y push a main hechos. Cerrado.
- **1.2.5~beta1** (Claude, 11/12/2026, aprobado por el usuario): nuevo icono principal de Iris en Kodi (`iris_logo2.png`). Solo cambia el icono del addon; fanart e imágenes internas intocados. **Probado en Kodi local:** la versión 1.2.5~beta1 se instaló correctamente y se verificó visualmente el nuevo icono (perro con bobina). Se comprobó por logs y JSON-RPC (puerto 9090 TCP). Todo OK. Archivos: `iris_logo2.png`, `addon.xml`, `kodiutil.py`, `build_repo.py`, `CHANGELOG.md`.
- **Prueba de paginación en Kodi real** (Claude, 09/12/2026, 1.2.3~beta6): Películas, Estrenos y Series: «Siguiente» abre la página 2, «« Anterior» vuelve a la 1 y el botón atrás vuelve a la página anterior. No se cambió código.
- **1.2.3 publicada como estable** (Claude, 09/12/2026): aprobado por el usuario tras la beta8. Versión del add-on en `addon.xml` pasa de `1.2.3~beta8` a `1.2.3`. El repositorio estable no incluye el repositorio beta.
- **1.2.3~beta8** (Claude, 09/12/2026): orden de fuentes en la ficha y al elegir capítulo: primero Torrentio, luego Peerflix y al final Telegram; dentro de cada uno, de más calidad a menos y por peers. Antes la calidad mandaba sobre el proveedor.
- **1.2.3~beta7** (Claude, 09/12/2026): quitada del menú de mantener pulsado la opción propia de Iris «Añadir a Favoritos de Kodi»; queda la de Kodi «Añadir a favoritos», que hace lo mismo. Se pierde el aviso «ya está en Favoritos».
- **1.2.4 publicada** (Claude, 09/12/2026, pedido por el usuario): publica todo lo probado en las betas 1.2.3~beta5 a beta22. Canal Estable = 1.2.4. Siguiente beta: 1.2.5~beta1. Archivos: addon.xml, CHANGELOG.md.
- **1.2.3~beta22** (Claude, 09/12/2026, aprobado por el usuario): encabezado de temporadas y capítulos «Series · Nombre»; películas dentro de «Por año» o «Por género» «Películas · valor». Kodi sigue anteponiendo su ruta («Vídeos / Iris / …»). Archivo: navigator.py (`show_seasons`, `show_episodes`, `show_filtered`).
- **1.2.3~beta21** (Claude, 09/12/2026, aprobado por el usuario): dentro de un año (películas y series) la vista pasa de Muro de iconos a Lista ampliada. Por año y Por género siguen en Muro de iconos; dentro de un género sigue en Lista ampliada. Archivo: navigator.py (`show_filtered`).
- **1.2.3~beta20** (Claude, 09/12/2026, aprobado por el usuario, «es la imagen final»): nuevo icono principal (perro con bobina) en `iris_logo.png` del add-on y de `repository.topiris` y `repository.topiris.beta`. Repositorios a 1.0.3 para que Kodi refresque el icono. Archivos: iris_logo.png (×3), addon.xml (×3), CHANGELOG.md.
- **1.2.3~beta19** (Claude, 09/12/2026, pedido por el usuario): la lista de años («Por año», películas y series) pasa de Lista ampliada a Muro de iconos. Comprobado antes: dentro de un año ya estaba en Muro de iconos. Archivo: navigator.py (`byyear_menu`).
- **1.2.3~beta18** (Claude, 09/12/2026, aprobado por el usuario): imagen de terror para películas (género Terror, id 27) y para series en el género Misterio (`genres/tv_9648.png`). Las series no tienen género Terror en TMDB. Películas Misterio conserva su imagen. Archivo: navigator.py (`_genre_icon`).
- **1.2.3~beta17** (Claude, 09/12/2026, aprobado por el usuario): imágenes propias para las carpetas «Por año» y «Por género» de Películas y Series (`resources/media/series_year.png`, `series_genre.png`, `movies_year.png`, `movies_genre.png`). Archivo: navigator.py (`catalog_menu`).
- **1.2.3~beta16** (Claude, 09/12/2026, aprobado por el usuario): imágenes propias por género en la lista de géneros (`resources/media/genres/<id TMDB>.png`). Géneros sin imagen (Historia, Terror, Música, Romance, Thriller, News…) usan el icono genérico. Archivo: navigator.py (`_genre_icon`).
- **1.2.3~beta6** (Claude, 09/12/2026): «« Anterior» pasa arriba de la lista y «Siguiente »» al final (películas, estrenos, series, búsqueda y listas en vivo). Probado en el Kodi de este equipo: en Series, «Siguiente» abre la página 2, «Anterior» vuelve a la 1 y atrás vuelve a la 2. No he podido confirmar a ojo si el icono de carpeta sigue en la fila en vista de lista.
- **1.2.3~beta5** (Claude, 09/12/2026): el botón de ajustes decía «este add-on no se puede configurar». Causa: en `settings.xml` puse un encabezado `<settings version="1">` que Kodi 20 no acepta; vuelve a `<settings>`. Probado en el Kodi de este equipo: se abre «Ajustes del Add-on».
- **Prueba en Kodi real** (Claude, 09/12/2026, 1.2.3~beta4): reproducido Breaking Bad 1x01 hasta el 98 % → se guardó como visto y el servicio abrió la elección de fuente de 1x02. Reproducido 5x16 (último de la serie) hasta el 97 % → guardado como visto y no se abrió ningún siguiente; el aviso «Serie finalizada» no se pudo confirmar en pantalla. Chernobyl 1x05 no tiene fuentes con peers. No se cambió código.
- **1.2.3~beta4** (Claude, 09/12/2026): probado en el Kodi de este equipo. El botón atrás saltaba de la página 2 a la carpeta «Add-ons» porque Kodi sustituía la página 1 al abrir la 2. Ahora «Siguiente» y «Anterior» abren la página en su propia ventana (`action=go`, con una pausa de 1,5 s para que Kodi termine de cerrar la carpeta). Resultado: página 2 → atrás → página 1 → atrás → menú principal. Archivo: navigator.py.
- **1.2.3~beta3** (Claude, 09/12/2026, aprobado por el usuario, opción «dos filas, sin carpeta»): «Anterior» y «Siguiente» usan `resources/media/vacio.png` (transparente) en vez de las flechas, así Kodi no pone su icono de carpeta. Kodi no permite dos botones en la misma fila; por eso van en filas separadas. Comprobado con `Files.GetDirectory` en el Kodi de este equipo. Pendiente: marca de visto, siguiente capítulo y botón atrás (sin probar).
- **1.2.3~beta2** (Claude, 09/12/2026): probado en el Kodi de este equipo (Iris 1.2.3~beta1 copiada y activada). Vistas comprobadas: menú y temporadas «Lista amplia», películas/estrenos/series «Lista», episodios «Muro de información». Corregido: `main_menu` no comprobaba GitHub (faltaba `from . import catalog`) y las búsquedas en carpeta salían en muro (ahora «Lista ampliada»). Sin probar todavía: marca de visto, siguiente capítulo y botón atrás.
- **1.2.3~beta1** (Claude, 09/12/2026, aprobado por el usuario): ajustes reducidos a Telegram y Reproducción; vistas fijas (menú y temporadas lista ampliada, películas/estrenos/series/búsqueda lista, episodios muro de información); sin «Seguir viendo» en el menú; búsqueda local sobre la caché de GitHub; al terminar un capítulo se abre el menú de fuentes del siguiente («Serie finalizada» al final). Pendiente: «« Anterior» y «Siguiente »» en una misma línea (ventana propia) y revisar el botón atrás. Archivos: navigator.py, service.py, settings.xml, addon.xml, CHANGELOG.md.
- **Canal Estable sin beta** (Claude, 09/12/2026, pedido por el usuario): el repositorio público ya no lista `repository.topiris.beta`; el canal Beta sigue en `/beta/` solo para este PC. Se borró la release «Iris 1.2.2-beta1» (y su etiqueta) y el zip del repositorio Beta de la release 1.2.2. Archivos: `tools/build_repo.py` (`--sin-beta`), `.github/workflows/ci.yml`.
- **1.2.2 publicada** (Codex, 08/12/2026, pedida por el usuario): promoción sin
  cambios funcionales de `1.2.2~beta1` a estable para que actualicen los Kodi del
  canal Estable. Archivos: `plugin.video.topiris/addon.xml`, `CHANGELOG.md` y
  `AGENT_SYNC.md`. Validado con `build_repo.py --check`.
- **1.2.2 publicada** (Claude, 08/12/2026, pedido por el usuario): icono principal y fanart nuevos. Para que Kodi no use la imagen vieja guardada, los archivos se renombran a `iris_logo.png` e `iris_fanart.jpg` (plugin y los dos repositorios, que suben a 1.0.2). Se actualizaron `kodiutil.py`, `tools/build_repo.py` y `README.md`. Canal Estable = 1.2.2. Siguiente beta: 1.2.3~beta1.
- **1.2.2~beta1** (Claude, 08/12/2026, aprobado por el usuario): se canceló la carga 48065223751 y su registro mostró que Peerflix (429) frenaba todo (131 esperas de hasta 120 s; 200 títulos en 43 min). `torrent_finder.PATIENT` pasa a ser un conjunto de proveedores: en la caché solo se espera con paciencia a Torrentio; Peerflix descansa 10 min (`_BROKEN`) y su «no» dudoso se repasa al día siguiente. `build_catalog.py`: las tres listas se comprueban por turnos, publica cada 20 min por tiempo (no solo cada 200) y `reset_limits()` en el bucle. Kodi: `catalog.check_updates()` mira `info.json` al abrir el menú principal (máx. 1 vez/min) y baja las listas si cambió `updated`; el servicio lo hace cada 30 min. El usuario aprobó incluir las mejoras locales de Codex en esta beta. Archivos: torrent_finder.py, build_catalog.py, catalog.py, navigator.py, service.py, addon.xml, CHANGELOG.md.
- **Regla nueva** (Claude, 08/12/2026, pedida por el usuario): avisar antes de aplicar cualquier cambio y esperar su visto bueno; todo cambio aplicado se anota aquí (regla 0).
- **Mejoras locales sin publicar** (Codex, 08/12/2026): escrituras JSON atómicas
  resistentes a concurrencia y a bloqueos breves de Windows; catálogos locales sin
  espera de red, índice reutilizado y actualización paralela; TMDB usa la caché
  anterior si falla la red; Torrentio/Peerflix ya no dejan consultas vivas hasta un
  minuto. Archivos: `kodiutil.py`, `catalog.py`, `catalog_tmdb.py`,
  `torrent_finder.py`. Validado con `build_repo.py --check` y pruebas funcionales;
  sin cambio de versión, commit, push ni publicación.
- **1.2.1 publicada** (Claude, 08/12/2026): betas 1~8 aprobadas por el usuario. Canal Estable = 1.2.1. Siguiente beta: 1.2.2~beta1.
- **1.2.1~beta8** (Claude): el servicio desactiva una vez por aparato el ajuste de Kodi `filelists.showparentdiritems` (carpeta «..» arriba de las listas), apuntado en `prefs.json`. Archivo: service.py.
- **1.2.1~beta7** (Claude): caché de GitHub con mínimo 800 por lista y publicación a medias cada 20 min; Kodi ya no comprueba en el momento al pasar de página; ficha más rápida con Peerflix saturado; creado este archivo.
- **1.2.1~beta6** (Claude): flecha «Anterior» junto a «Siguiente»; Peerflix saturado descansa 10 min.
- **1.2.1~beta5** (Claude): flecha «Siguiente» propia al final de la página.
- **1.2.1~beta4** (Claude): icono principal renombrado a `iris_icon.png` (Kodi mostraba el viejo).
- **1.2.1~beta3** (Claude): nombre Iris, iconos nuevos, menú de 5 opciones, 2 enlaces por fuente y calidad, caché diaria en GitHub.
- **1.2.1~beta2** (Claude): enlaces separados por fuente, 200 pósters por página, entrada siempre por el menú principal, capítulos vistos.
- **1.2.1~beta1** (Claude): ficha con sinopsis a la derecha; solo títulos con enlaces.
- **1.2.0** publicada (Claude): repositorio Kodi propio. Es la que tienen el Android TV y el resto de Kodi.

---

## 7. Plantilla para anotar cambios

```
- **X.Y.Z~betaN** (agente): qué cambió y por qué. Archivos: ruta1, ruta2. Pendiente: …
```
