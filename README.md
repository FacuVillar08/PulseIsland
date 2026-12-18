# PulseIsland

<p align="center">
  <img src="docs/media/hero.png" alt="Isla: barra dinámica para Windows" width="100%">
</p>

<p align="center">
  <strong>Tu actividad, a un vistazo.</strong><br>
  Una isla de escritorio para seguir agentes de IA, controlar Spotify y recibir avisos de reuniones.
</p>

<p align="center">
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?logo=windows&logoColor=white">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB?logo=python&logoColor=white">
  <img alt="Qt" src="https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white">
</p>

<p align="center">
  <a href="#inicio-rápido">Inicio rápido</a> ·
  <a href="#vista-previa">Vista previa</a> ·
  <a href="#integraciones">Integraciones</a> ·
  <a href="#privacidad-y-permisos">Privacidad</a> ·
  <a href="#documentación">Documentación</a>
</p>

## Vista previa

<table>
  <tr>
    <td width="50%"><img src="docs/media/compact.png" alt="Isla compacta con reloj, agente y carátula"></td>
    <td width="50%"><img src="docs/media/music.png" alt="Reproductor de Spotify expandido"></td>
  </tr>
  <tr>
    <td><strong>Compacta</strong><br>Hora, actividad y música en el borde superior.</td>
    <td><strong>Spotify</strong><br>Carátula, controles y fondo inspirado en sus colores.</td>
  </tr>
</table>

<details>
  <summary>Ver los estados de demostración</summary>
  <p><img src="assets/preview.png" alt="Estados de aviso, sesiones, música y reloj" width="500"></p>
  <p>Render de demostración generado por Isla con sesiones simuladas.</p>
</details>

## Qué ofrece

- **Sesiones simultáneas.** Agrupá conversaciones por herramienta, consultá su estado y abrí el chat de origen cuando haya un enlace disponible.
- **Avisos discretos.** Identificá tareas en curso, terminadas o que necesitan atención. Ajustá intensidad, sonido y visibilidad.
- **Música integrada.** Pausá, cambiá de pista y ajustá el volumen de Spotify cuando Windows exponga una sesión compatible.
- **Pantallas y navegación.** Elegí monitor, plegá la isla al usar un navegador y ocultala o movela al otro monitor durante pantalla completa.
- **Inicio opcional.** Activá el inicio con Windows desde Configuración → Opciones.
- **Recuperación.** Un supervisor independiente detecta si la interfaz deja de responder y reinicia Isla.

## Inicio rápido

> **Plataforma actual: Windows 10 y 11 x64.** macOS y Linux todavía no están disponibles. Isla utiliza APIs específicas de Windows para la interfaz, el audio y el inicio automático.

### Windows

Necesitás [Python x64 3.11–3.14](https://www.python.org/downloads/windows/) con **Add Python to PATH** y conexión a internet. Para usar los comandos siguientes, instalá también [Git](https://git-scm.com/download/win).

Abrí PowerShell en la carpeta donde quieras guardar PulseIsland y ejecutá

```powershell
git clone https://github.com/FacuVillar08/PulseIsland.git
cd PulseIsland
.\install.cmd
```

El instalador crea el entorno virtual, instala las dependencias y abre Isla. No requiere permisos de administrador.

También podés descargar el proyecto desde [Descargar ZIP](https://github.com/FacuVillar08/PulseIsland/archive/refs/heads/main.zip). Extraé el ZIP en una carpeta permanente y ejecutá **install.cmd**.

Para abrirlo después, ejecutá **Isla.cmd**. Para probar la interfaz con datos simulados, cerrá Isla y ejecutá **Demo.cmd**.

Abrí **Configuración** desde la isla o la bandeja y conectá las fuentes que quieras usar. Para agentes también podés ejecutar **Conectar.cmd** y revisar los hooks y permisos de cada cliente.

En **Configuración → Opciones → Pantalla de Isla** aparecen los monitores conectados. Elegí uno o **Todas las pantallas**. En ese modo, al acercar el puntero a una copia se activa la interacción en ese monitor.

### Instalación asistida con Claude o Codex

Compartí [PulseIsland](https://github.com/FacuVillar08/PulseIsland) con Claude o Codex y copiá este pedido

> Instalá PulseIsland desde https://github.com/FacuVillar08/PulseIsland en Windows siguiendo AGENTS.md. Ejecutá install.cmd --check y las pruebas. Mostrame los hooks que se agregarían y dejame elegir cuáles conectar. Abrí Isla.cmd y conservá mis permisos actuales.

## Cómo usarla

| Acción | Resultado |
| --- | --- |
| Pasar el mouse sobre un grupo | Ver sus sesiones |
| Pasar el mouse sobre el título de una sesión | Consultar el último mensaje disponible |
| Pasar el mouse sobre la carátula | Abrir el reproductor |
| Hacer clic en el cuerpo | Fijar o liberar el panel |
| Clic derecho o icono de bandeja | Abrir el menú |
| Rueda sobre la lista | Recorrer sesiones adicionales |

## Integraciones

| Fuente | Configuración |
| --- | --- |
| Claude Code, Codex y Cursor | Hooks locales. Revisá los comandos y la confianza en cada cliente. |
| ChatGPT web | Extensión local opcional para Chrome o Edge, con código de emparejamiento. |
| Spotify | Detección mediante sesiones multimedia de Windows. Los controles dependen de la sesión disponible. |
| Microsoft Teams | Aplicación pública de Microsoft Entra y permisos delegados de Graph. |
| Google Meet | Google Calendar API y autorización OAuth de escritorio de solo lectura. |
| Grok y DeepSeek | Integraciones previstas, todavía deshabilitadas. |

Las conexiones dependen de las capacidades y versiones de cada servicio. Consultá la [referencia de integraciones](docs/REFERENCE.md) para los pasos de autorización y sus límites.

### Claude Desktop y terminal

Claude Code y Cursor usan hooks locales de usuario. Esto incluye sus CLI cuando cargan esos hooks. Reiniciá las sesiones existentes después de configurarlos y revisá la confianza que solicite cada cliente. Algunas versiones de Cursor CLI omiten eventos, por lo que conviene verificar un turno real.

Para sesiones **Code** de Claude Desktop, Isla también consulta en modo lectura el índice local y los finales de transcripción disponibles. El formato puede cambiar y las sesiones remotas pueden tardar en aparecer.

El chat normal de Claude queda excluido de Isla. Claude Code se detecta mediante hooks y, para Code de escritorio, mediante los archivos locales disponibles.

Referencias: [hooks de Claude Code](https://code.claude.com/docs/en/hooks), [limitaciones de plugins en Chat](https://support.claude.com/en/articles/13837440-use-plugins-in-claude), [hooks de Cursor CLI](https://forum.cursor.com/t/how-do-hooks-work-in-cursor-cli/150201) y [ejemplo de lectura del índice de Claude Desktop](https://github.com/hyukjunlim/ttokttok-pet).

## Privacidad y permisos

Isla guarda datos locales en `%LOCALAPPDATA%\Isla`. Los hooks pueden guardar el último mensaje para la vista previa, junto con identificadores, estado y fechas. Los registros se eliminan según su ciclo de vida. Revisá el código antes de habilitar conexiones.

La búsqueda opcional de portadas en iTunes envía título y artista a Apple. Teams y Google requieren autorización. La extensión web comparte datos con el puente local emparejado. No publiques tokens, credenciales ni respaldos de configuración.

El código fuente no incluye claves de API ni tokens de acceso preconfigurados. Algunas integraciones guardan credenciales localmente después de autorizarse, por ejemplo el token de Google en `%LOCALAPPDATA%\Isla\google-token.json` y los códigos de la extensión en el almacenamiento local del navegador. Las claves administrativas opcionales se leen desde variables de entorno. Mantené esos datos fuera del repositorio.

## Desarrollo y validación

```powershell
.\install.cmd --check
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe hooks.py preview claude codex cursor
```

La interfaz está hecha con Python y PySide6. El supervisor y las integraciones se ejecutan localmente. El consumo varía según las animaciones, la música y las fuentes activas.

## Documentación

- [Referencia de instalación e integraciones](docs/REFERENCE.md)
- [Guía de diseño y validación](GUIDANCE.md)
- [Instrucciones para asistentes de instalación](AGENTS.md)

Los logotipos pertenecen a sus titulares. Los iconos de Claude, Codex y Cursor proceden de [Lobe Icons](https://github.com/lobehub/lobe-icons), bajo [licencia MIT](assets/LICENSE-icons).
