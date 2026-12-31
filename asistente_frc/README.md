# Asistente de FIRST Robotics

Responde preguntas en español sobre programación, electrónica y mecánica de FRC. Busca en la documentación, explica en español lo que encuentra y da la dirección de cada fuente.

## Uso

```bash
python asistente_frc/indexar.py            # una vez: descarga las fuentes y crea el índice
python asistente_frc/descargar_modelo.py   # una vez: modelo para explicar (2.6 GB)
python asistente_frc/ejemplos.py           # una vez: código de GitHub (77 MB)
python asistente_frc/asistente.py          # conversar en la terminal
python asistente_frc/web.py                # o en el navegador: http://127.0.0.1:8001
python asistente_frc/opiniones.py          # opiniones de la página web
python asistente_frc/verificadas.py        # respuestas verificadas por los mentores
```

Necesita también el chat entrenado de [`chat_transformer`](../chat_transformer/README.md). Sin el modelo de explicaciones también funciona, pero muestra solo el texto original.

| Orden | Función |
|---|---|
| `/java`, `/python`, `/c++` | Elige el lenguaje de los ejemplos de código |
| `/ver 2` | Muestra y explica el ejemplo de GitHub número 2 |
| `/ver 2 completo` | Muestra el archivo entero |
| `/explicar` | Activa o quita las explicaciones |
| `/original` | Muestra el texto original de la última respuesta |
| `/salir` | Termina |

La primera vez se descarga el modelo de búsqueda. Después puede funcionar sin internet.

## Cómo funciona

Cada mensaje sigue uno de tres caminos:

| Mensaje | Quién responde |
|---|---|
| Pregunta técnica | El buscador encuentra los fragmentos y Gemma los explica, con sus enlaces |
| Charla | El Transformer entrenado en este proyecto |
| Otra cosa | Dice que no encontró nada fiable |

El buscador combina dos métodos:

- **Por significado**: un modelo multilingüe ya entrenado relaciona preguntas en español con textos en inglés.
- **Por palabras (BM25)**: programado aquí con NumPy, encuentra nombres exactos como `PIDController`. Un glosario traduce los términos habituales de FRC.

### Página web

`web.py` abre el mismo asistente en el navegador, en el puerto 8001 (o el que indiques: `python asistente_frc/web.py 8080`). Al arrancar muestra dos direcciones: una para esta computadora y otra para el resto de la red privada, para que lo use todo el equipo.

- Cada navegador tiene su propia conversación. "Nueva conversación" la reinicia.
- Arriba se elige el lenguaje del código y si se explica en español. Las fuentes aparecen como tarjetas con enlace, el código tiene un botón para copiarlo y los ejemplos de GitHub se abren con un clic.
- Se adapta al modo claro u oscuro del dispositivo y funciona en el celular. No usa recursos de internet: todo se sirve desde esta computadora.
- La respuesta aparece mientras se escribe. Como todo corre en la CPU, se responde a una persona a la vez; las demás ven "Esperando turno".
- El asistente no tiene contraseña: cualquiera en la misma red puede usarlo. Solo el panel de mentores pide clave. No lo abras a internet: además de la seguridad, la licencia de CTRE no permite publicar las explicaciones.

### Opiniones

Debajo de cada respuesta aparece "¿Te sirvió?" con dos botones. "Sí" guarda solo la pregunta. "No" pide elegir un motivo (datos incorrectos, no respondió lo que pregunté, fuentes equivocadas, incompleta, el código no sirve u otro) y, de forma opcional, un comentario, la respuesta que se esperaba y dónde se leyó. El botón "Sugerencias" de la cabecera recoge ideas sobre el asistente en general.

Todo se guarda en `equipo/opiniones.jsonl`, en esta computadora y sin decir quién escribió. Se revisa en el panel de mentores o en la terminal:

```bash
python asistente_frc/opiniones.py           # resumen, respuestas malas y sugerencias
python asistente_frc/opiniones.py --todas   # también las respuestas útiles
```

El resumen da el porcentaje de respuestas útiles y los motivos más frecuentes: sirve para decidir qué corregir primero.

### Panel de mentores y respuestas verificadas

En `http://<dirección>:8001/mentores` (enlace "Mentores" al pie de la página). Pide una clave que se crea sola al primer arranque, en `asistente_frc/equipo/clave_mentores.txt`; la terminal dice dónde está. Compártela solo con los mentores. Para cambiarla, borra el archivo y reinicia `web.py`.

| Pestaña | Para qué |
|---|---|
| Pendientes | Respuestas marcadas como malas y sugerencias, con lo que esperaba quien preguntó |
| Revisadas | Las resueltas o descartadas; se pueden reabrir |
| Respuestas verificadas | Las escritas por mentores, y un cuadro para probar qué pregunta encuentra cada una |
| Nueva respuesta | Escribir una respuesta verificada; desde una opinión se rellena sola |

**Cómo corregir una respuesta mala:**

1. Lee la pregunta, lo que respondió el asistente y lo que esperaba quien preguntó.
2. **Comprueba el dato en la fuente oficial.** Lo que escribe un estudiante es una pista, no la verdad.
3. Pulsa "Escribir respuesta verificada". Pon varias formas de hacer la pregunta (una por línea), la respuesta en español, la fuente exacta y tu nombre. Al guardar, la opinión queda resuelta.
4. Prueba en "Respuestas verificadas" cómo la preguntaría un estudiante.

Si el problema es del buscador o del modelo y no de un dato concreto (por ejemplo, siempre falla con un producto), márcala resuelta cuando se corrija el código.

**Cómo las usa el asistente:** antes de buscar en la documentación, compara la pregunta con las verificadas usando el mismo modelo de búsqueda.

- Si se parecen mucho (0,96 o más), muestra la respuesta del mentor **tal cual, sin pasarla por Gemma**, con su nombre, la fecha y la fuente.
- Si se parecen bastante (0,92 a 0,96), la muestra como "respuesta verificada para una pregunta parecida", con la pregunta a la que responde, y después lo que dice la documentación.
- Nunca usa la de otro producto: una respuesta sobre el Talon FX no sale para el SPARK MAX.

Los umbrales salen de 17 pares de preguntas de prueba: ninguno los separa perfectamente, por eso conviene escribir varias formas de preguntar. `python asistente_frc/verificadas.py` comprueba que cada forma encuentre su propia respuesta.

Las respuestas verificadas sirven también para lo que no está en la documentación: datos del robot del equipo (IDs de CAN, puertos) o, cuando salga, el manual del juego.

La carpeta `equipo/` (clave, opiniones y respuestas verificadas) no se sube a Git: es del equipo y las respuestas pueden resumir documentación con licencia restrictiva. **Haz copia de esa carpeta**: no se puede regenerar.

### Preguntas seguidas

Entiende las preguntas que dependen de la anterior: después de "explícame el PID con código" puedes escribir "¿y en Python?", "¿para qué sirve la I?" o "¿y de otros equipos?". Gemma completa la pregunta, y la respuesta empieza con "(Entendido como: ...)" para que veas si la interpretó bien. Solo recuerda la última pregunta técnica. Sin el modelo de explicaciones, solo funcionan los cambios de origen, como "¿y en github?".

### Código

Si la pregunta pide código o un ejemplo ("explícame el PID con código"), se muestran los ejemplos de la documentación **copiados, no escritos por el modelo**, y después la explicación de cada uno. Salen en el lenguaje elegido; también puedes nombrarlo en la pregunta ("en python"). Si no hay ejemplos en ese lenguaje, se muestran en otro y se avisa. Son fragmentos: no siempre forman un programa completo.

### Código de GitHub

`ejemplos.py` busca en una copia local de proyectos de la temporada 2026: 1474 archivos en Java, Python y C++.

- Al pedir código, la respuesta termina con una lista de ejemplos de proyectos. `/ver` los muestra.
- Si la pregunta menciona GitHub, o pide código "de equipos", "de fabricantes" u "oficial", responde directamente con ellos. También vale un equipo concreto: "código de shooter del equipo 1540".
- Cada ejemplo muestra su autor, su licencia y un enlace al archivo exacto.

| Autor | Tipo | Proyecto | Licencia |
|---|---|---|---|
| WPILib | oficial | [wpilibsuite/allwpilib](https://github.com/wpilibsuite/allwpilib/tree/1fd159938f65ee9d0b22c8a369030b68e0efa82c) | BSD-3-Clause |
| RobotPy | oficial | [robotpy/examples](https://github.com/robotpy/examples/tree/70cfcfc3965229309c3b0b6264e1789225d080b0) | BSD-3-Clause |
| REV Robotics | fabricante | [REVrobotics/REVLib-Examples](https://github.com/REVrobotics/REVLib-Examples/tree/6b03aa4537a4d3c6e0362db486860fe4186f9df9) | BSD-3-Clause |
| REV Robotics | fabricante | [REVrobotics/MAXSwerve-Java-Template](https://github.com/REVrobotics/MAXSwerve-Java-Template/tree/b6145898c3103c22dc060c8133f6672a8afa1844) | BSD-3-Clause |
| PhotonVision | fabricante | [PhotonVision/photonvision](https://github.com/PhotonVision/photonvision/tree/a5be3d062ce5c145f4a759b0207057f218cda6b3) | MIT |
| Limelight | fabricante | [LimelightVision/limelightlib-wpijava](https://github.com/LimelightVision/limelightlib-wpijava/tree/7a3f813935f0db89e99dbaebd4b075a5946cc1cd) | MIT |
| Limelight | fabricante | [LimelightVision/limelightlib-wpicpp](https://github.com/LimelightVision/limelightlib-wpicpp/tree/9397f8883cc1dc5d8876e8f28eebb19077f648de) | MIT |
| Equipo 6328 | equipo | [Mechanical-Advantage/RobotCode2026Public](https://github.com/Mechanical-Advantage/RobotCode2026Public/tree/5f53c922f3bac7607c73b57f71a4e3fa2c1c95f3) | MIT |
| Equipo 5000 | equipo | [hammerheads5000/2026Rebuilt](https://github.com/hammerheads5000/2026Rebuilt/tree/279745f273441470f86b78dece9d9c8653db0e2c) | MIT |
| Equipo 694 | equipo | [StuyPulse/StuyPlus-2026](https://github.com/StuyPulse/StuyPlus-2026/tree/732c6bfab68502941443c553dab9ecc14b7d0779) | MIT |
| Equipo 4915 | equipo | [Spartronics4915/2026-Rebuilt](https://github.com/Spartronics4915/2026-Rebuilt/tree/4e46806189dab9ac701b6202adfd11d7e84dde42) | MIT |
| Equipo 2910 | equipo | [FRCTeam2910/2026CompetitionRobot-Public](https://github.com/FRCTeam2910/2026CompetitionRobot-Public/tree/921c85bf725fbd9c488eb7d557e0e065640da095) | MIT |
| CurtinFRC | equipo | [CurtinFRC/2026-Rebuilt](https://github.com/CurtinFRC/2026-Rebuilt/tree/c5b14932c6ec97302b9b212264bbffe04bd3c720) | MIT |
| Equipo 1540 | equipo | [flamingchickens1540/robot2026](https://github.com/flamingchickens1540/robot2026/tree/f59a598093d7da52bc0823b3542102b32ea6cbba) | MIT |
| Equipo 4533 | equipo | [4533-phoenix/frc-2026-robot](https://github.com/4533-phoenix/frc-2026-robot/tree/0562b3e925a8fecc90e870e74b5171d786176531) | BSD-3-Clause |
| Equipo 4593 | equipo | [RapidAcceleration-4593/2026RapidAcceleration](https://github.com/RapidAcceleration-4593/2026RapidAcceleration/tree/e8917336ffd1704ce09c12731e3569c83481ce7b) | BSD-3-Clause |
| Equipo 6622 | equipo | [stan-robotix-6622/2026-StanRobotix-FRC](https://github.com/stan-robotix-6622/2026-StanRobotix-FRC/tree/b46b954fb0e7eedc53e1478cc3bbba30492b2c27) | MIT |
| Equipo 6722 | equipo | [LED-Robotics/Rebuilt-6722](https://github.com/LED-Robotics/Rebuilt-6722/tree/64f69bfcee1f4dc920dd7389bcae050b4355ddf5) | MIT |

Solo se incluyen proyectos con una licencia que permite reutilizarlos, y se omiten los archivos con cabecera GPL. Muchos equipos publican su código sin licencia propia: para buscarlos, la respuesta enlaza a la búsqueda de GitHub, que pide iniciar sesión. Por el mismo motivo faltan los proyectos de ejemplo de CTRE, aunque su documentación sí trae código de Phoenix 6.

**Para añadir un equipo**, comprueba que tenga un archivo `LICENSE` propio (`WPILib-License.md` no basta: cubre el código de WPILib), añade una línea a `PROYECTOS` y ejecuta `ejemplos.py` otra vez.

El código de un equipo está hecho para su robot. Revisa identificadores CAN, constantes y sentido de giro antes de usarlo, y respeta la licencia si lo copias.

### Explicaciones

Las redacta [Gemma 4 E2B](https://huggingface.co/unsloth/gemma-4-E2B-it-qat-GGUF) (Apache 2.0), un modelo ya entrenado que se ejecuta en esta computadora. Un modelo tan pequeño se equivoca, sobre todo al leer tablas, así que hay varias protecciones:

- Recibe solo los fragmentos encontrados, con la orden de no añadir nada y de citar cada idea.
- Los números, colores y nombres de código de cada frase se comparan con el fragmento que cita. Si no están, aparece un aviso **⚠**.
- Las filas de tablas relacionadas se muestran copiadas del original. **Si difieren de la explicación, valen las filas.**

## Fuentes

Se revisaron la licencia y el `robots.txt` de cada sitio en diciembre de 2026.

| Fuente | Fragmentos | Permiso | Cubre sobre todo |
|---|---|---|---|
| [WPILib 2027](https://docs.wpilib.org/en/stable/) y [frcdocs](https://frcdocs.wpilib.org/en/stable/) | 2193 | CC BY 4.0 | Programación, electrónica y Systemcore |
| [West Coast Products](https://docs.wcproducts.com/) | 2800 | `robots.txt` autoriza búsqueda, uso y entrenamiento de IA | Mecánica: cajas de engranes, swerve, estructura, GreyT |
| [REV Robotics](https://docs.revrobotics.com/) | 1935 | `robots.txt` autoriza búsqueda, uso y entrenamiento de IA | Motores, controladores y estructura |
| [Game Manual 0](https://gm0.org/) | 627 | CC BY-NC 2.0, **sin uso comercial** | Mecánica y diseño |
| [PhotonVision](https://docs.photonvision.org/) | 316 | GPL-3.0 | Visión |
| [CTR Electronics, Phoenix 6](https://v6.docs.ctr-electronics.com/en/stable/) | 419 | CC BY-NC-ND 4.0, **sin uso comercial ni publicar adaptaciones** | Kraken, Talon FX, CANcoder, Pigeon 2, CANivore |
| [PathPlanner](https://pathplanner.dev/) | 84 | MIT | Trayectorias y autónomos |
| [LimelightHelpers](https://github.com/LimelightVision/limelightlib-wpijava) | 84 | MIT | Métodos de la biblioteca de Limelight |
| [Glosario de LearnFRC](https://github.com/kidflash2jahaan/LearnFRC) | 73 | CC BY-NC-SA 4.0, **sin uso comercial; las adaptaciones con la misma licencia** | Términos, incluidos los premios |
| `Documentos del equipo` | los que añadas | los que descargues a mano | Manual del juego, guías de premios |

**Importante:** la licencia de CTRE permite usar su documentación y adaptarla en privado, pero no publicar adaptaciones. Las explicaciones en español podrían considerarse una. Por eso este asistente es para uso interno del equipo: no lo abras a internet ni publiques el índice de `salida/`. Esto es una lectura de la licencia, no un consejo legal; ante la duda, pregunta a CTRE.

Cuando existe traducción oficial de WPILib al español, se muestra esa versión (258 fragmentos; las traducciones aún no alcanzan a la documentación de 2027). El resto del texto original está en inglés.

**Fuentes descartadas:**

- **Documentación web de Limelight**: no indica una licencia. El asistente solo enlaza a su búsqueda. De Limelight se usa la biblioteca, que es MIT.
- **Chief Delphi**: su `robots.txt` indica `ai-train=no`. El asistente solo enlaza a la búsqueda del foro, sin copiar mensajes.
- **FRCDesign.org** y **The Thrifty Bot**: no indican una licencia. Haría falta pedir permiso.
- **AndyMark**: su `robots.txt` indica `ai-train=no`.
- **Onshape** (guías y ayuda): sus términos de uso prohíben el acceso automático y la minería de datos.
- **Lecciones de LearnFRC**: el texto es CC BY-NC-SA 4.0, pero los términos del sitio prohíben el scraping y las lecciones solo están en la web. Se usa el glosario, que está en su repositorio de GitHub. Para las lecciones habría que pedir al autor una copia o permiso.
- **firstinspires.org** (premios, recursos): sus términos prohíben robots y descargas automáticas; permiten descargar a mano para uso personal y no comercial. Esos documentos pueden ir en la carpeta de documentos del equipo.

### Documentos del equipo

Para añadir algo descargado a mano (el manual del juego, las guías de premios de FIRST...), ponlo en `datos/frc/Documentos del equipo/` y vuelve a ejecutar `indexar.py`. Admite PDF, HTML, Markdown y texto. Un archivo opcional `fuentes.txt` da a cada uno su nombre y la dirección de origen, para que la respuesta enlace a ella:

```
manual-2027.pdf | Manual del juego 2027 | https://...
```

Sin dirección, la fuente se cita con el nombre del archivo, sin enlace. Si el nombre de un documento incluye "manual", las preguntas de reglamento dejan de remitir al manual oficial y se buscan en él. Revisa que tengas permiso para usar cada documento y no lo publiques: la carpeta `datos/` no se sube a GitHub.

## Resultados

`python asistente_frc/evaluar_buscador.py` comprueba si aparece una página correcta entre los tres primeros resultados.

| Prueba | Resultado |
|---|---|
| Preguntas usadas para ajustar el buscador | 29 de 30 |
| Segundo grupo de preguntas | 16 de 16 |
| Phoenix 6, PathPlanner y Limelight | 15 de 16 |
| Temas ajenos que no responde como técnicos | 10 de 10 |
| Charla reconocida | 10 de 10 |

Con la documentación de 2027 se cambiaron tres preguntas que hablaban del roboRIO (ahora Systemcore) y se aceptan las páginas que se movieron.

**Ninguna de estas cifras es independiente**: los tres grupos sirvieron para ajustar el buscador. La única medida con preguntas nuevas fue la primera del segundo grupo, **12 de 16**, con una versión anterior. Con preguntas reales conviene esperar algo más cercano a esa cifra.

`python asistente_frc/evaluar_codigo.py` comprueba de qué página sale el código al pedir un ejemplo: 16 de 16, también con casos usados para ajustarlo.

`python asistente_frc/evaluar_seguidas.py` mide las preguntas seguidas con 27 casos: acierta 27 de 27. Parte de esos casos sirvieron para ajustarlo.

`python asistente_frc/evaluar_explicaciones.py` redacta 12 explicaciones para revisarlas a mano. En la última revisión tardaron entre 5 y 26 segundos en un Intel Core i5-6500. En un caso (la presión del sistema neumático) respondió que la documentación no lo decía.

Durante el desarrollo cometió errores serios, como dar a un motor el torque de otro o interpretar mal una luz de fallo. Se corrigieron esos casos, pero pueden aparecer otros parecidos.

## Limitaciones

- Encontrar la página correcta no garantiza que el primer fragmento mostrado conteste la pregunta. Revisa también los otros enlaces.
- Las explicaciones pueden contener errores que la comprobación no detecte, por ejemplo una relación mal entendida entre dos datos correctos.
- Con Phoenix 6, PathPlanner y Limelight todavía falla en algunos temas. Por ejemplo, no explica cómo conectar un CANcoder a un Kraken ni cómo actualizar el firmware de un Kraken.
- Game Manual 0 está pensado para FTC. Sus principios mecánicos sirven, pero los tamaños, materiales y reglas pueden ser distintos en FRC.
- No incluye el manual del juego. Si preguntas por el peso o las medidas máximas del robot, o por el reglamento, te remite al manual oficial. **Comprueba siempre las reglas oficiales vigentes**.
- La documentación de WPILib es la de 2027 (Systemcore). Los proyectos de GitHub y parte de los fabricantes siguen siendo de 2026.
- La documentación de WCP es mucha y a veces tapa a Game Manual 0 en preguntas generales de mecánica ("¿cómo armo un elevador?" responde con el elevador de WCP).
- Los premios solo se cubren con el glosario de LearnFRC: definiciones breves, no los requisitos de cada premio.
- Antes de conectar electrónica, verifica los datos en la página original.
