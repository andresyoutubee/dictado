# Dictado

Habla y se escribe solo, en cualquier programa de Windows. Mantienes una tecla, hablas y el texto aparece donde tienes el cursor, ya corregido: con puntuación, sin muletillas y con tus correcciones resueltas («el lunes, no, mejor el martes» queda en «el martes»).

El programa es gratis. Usa Groq para pasar la voz a texto y para corregirla, con una clave que creas tú. Groq tiene un plan gratis con límites de uso: los tuyos los ves en [tu cuenta](https://console.groq.com/settings/limits).

## Instalarlo

1. [**Descarga Dictado**](https://github.com/andresyoutubee/dictado/releases/latest/download/Instalar-Dictado.exe) y ábrelo.
2. Si Windows muestra «Windows protegió su PC», aprieta **Más información** y después **Ejecutar de todas formas**. Aparece porque el programa no tiene una firma digital paga.
3. La primera vez te pide tu clave de Groq. Aprieta **Crear mi clave**, entra con tu cuenta, cópiala y pégala.

Necesitas Windows 10 u 11 de 64 bits y un micrófono.

## Usarlo

| Qué quieres | Cómo |
|---|---|
| Dictar | Mantén **Ctrl + Espacio**, habla y suelta |
| Hablar sin sostener la tecla | Dos toques rápidos para empezar y uno para terminar |
| Usar siempre un solo toque | En **Ajustes**, en «Cómo usarla», elige un toque para empezar y otro para terminar |
| Cancelar | Esc |
| Abrir la ventana | El ícono azul junto al reloj |

La tecla la eliges tú: en **Ajustes**, aprieta el botón de la tecla y toca la que quieras, por ejemplo F6 o un botón lateral del mouse. Ahí también puedes cambiar el micrófono y el idioma, y anotar nombres o marcas que suele oír mal.

## Tu voz y tus datos

- El micrófono se abre solo mientras dictas, salvo que actives «Siempre listo».
- El audio y el texto van a Groq para transcribir y corregir. No pasan por ningún otro servidor.
- Dictado mira en GitHub si hay una versión nueva. Si la hay, te muestra el botón **Actualizar**: la baja, la instala y se vuelve a abrir, con tu clave y tus dictados como estaban.
- Tu clave, tus ajustes y tus dictados quedan en tu PC, en `%LOCALAPPDATA%\Dictado`.

## Armarlo desde el código

Con Python 3.14, en la carpeta `armar`: crea un entorno `.venv`, instala `requirements.txt` y corre `armar.ps1`. Hace falta [Inno Setup 6](https://jrsoftware.org/isinfo.php).

---

Hecho por [Andresito](https://x.com/andresyoutubee)
