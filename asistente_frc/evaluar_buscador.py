"""Mide si el buscador encuentra la página correcta y si sabe callarse.

Uso:  python asistente_frc/evaluar_buscador.py
"""

# (área, pregunta, páginas correctas: basta con parte de la dirección)
PREGUNTAS = [
    ("programación", "¿cómo uso un controlador PID?", ["controllers/pidcontroller", "introduction-to-pid"]),
    ("programación", "¿qué es un subsistema en command based?", ["commandbased/subsystems", "commands-v2/subsystems", "what-is-command-based"]),
    ("programación", "¿cómo asigno un comando a un botón del control?", ["binding-commands-to-triggers"]),
    ("programación", "¿cómo ejecuto varios comandos en secuencia o en paralelo?", ["command-compositions"]),
    ("programación", "¿cómo subo el código al robot?", ["deploying-robot-code", "subcommands/deploy", "running-test-program"]),
    ("programación", "¿cómo leo los valores del joystick?", ["basic-programming/joystick"]),
    ("programación", "¿cómo calculo la posición del robot con swerve?", ["swerve-drive-odometry", "pose-estimators"]),
    ("programación", "¿cómo simulo mi robot sin tenerlo físicamente?", ["robot-simulation", "simulation-gui"]),
    ("programación", "¿cómo instalo WPILib?", ["wpilib-setup"]),
    ("programación", "¿cómo elijo el autónomo desde el dashboard?", ["choosing-an-autonomous", "labview-dashboard"]),
    ("programación", "¿cómo detecto los AprilTags?", ["apriltag", "photonvision"]),
    ("programación", "¿cómo enciendo una tira de LEDs?", ["addressable-leds"]),
    ("programación", "¿cómo ajusto las ganancias de un elevador?", ["tuning-elevator"]),
    ("programación", "¿cómo importo el código del año pasado?", ["importing-last-years"]),
    ("electrónica", "¿cómo cableo el robot?", ["wiring", "robot-battery"]),
    ("electrónica", "¿cómo conecto los cables del bus CAN?", ["can-wiring-basics"]),
    ("electrónica", "¿qué significan las luces de estado del Systemcore?", ["status-lights-ref"]),
    ("electrónica", "se me baja el voltaje y se apagan los motores, ¿qué es un brownout?", ["roborio-brownouts", "systemcore-brownouts"]),
    ("electrónica", "¿cómo cuido la batería del robot?", ["robot-battery", "wiring-best-practices"]),
    ("electrónica", "¿cómo configuro el radio?", ["radio-programming", "openmesh"]),
    ("electrónica", "¿cómo conecto un encoder?", ["encoders", "through-bore"]),
    ("electrónica", "¿para qué sirve un giroscopio?", ["gyros"]),
    ("electrónica", "¿cómo uso un interruptor de límite?", ["limit-switch", "digital-inputs", "proximity-switches", "limit"]),
    ("electrónica", "¿qué IP debe tener el robot?", ["ip-configurations", "networking-basics"]),
    ("electrónica", "¿cómo le pongo la imagen al Systemcore?", ["imaging-your-systemcore"]),
    ("mecánica", "¿cómo controlo un cilindro neumático?", ["solenoids", "pneumatic"]),
    ("mecánica", "¿cómo conecto el compresor y los tanques de aire?", ["wiring-pneumatics", "pneumatics", "pressure"]),
    ("mecánica", "¿qué transmisión o relación de engranes necesito?", ["hardware-tutorials/transmissions", "gear"]),
    ("mecánica", "¿qué motores puedo usar en el robot?", ["hardware-tutorials/motors", "motors/", "motor", "neo"]),
    ("mecánica", "¿cuál es la diferencia entre mecanum y tank drive?", ["wpi-drive-classes", "mecanum", "differential"]),
]
# Escritas después de ajustar el buscador con las anteriores, y sin volver a
# ajustarlo: dan una idea más honesta de cómo le irá con preguntas nuevas.
NUEVAS = [
    ("programación", "¿cómo guardo datos del partido para analizarlos después?", ["datalog", "telemetry"]),
    ("programación", "¿cómo filtro el ruido de un sensor?", ["filters"]),
    ("programación", "¿cómo hago que el robot siga una trayectoria?", ["trajector", "pathplanning", "ramsete"]),
    ("programación", "¿cómo sé de qué color es mi alianza en el código?", ["alliancecolor"]),
    ("programación", "¿cómo programo el robot en Python?", ["python", "creating-test-drivetrain"]),
    ("programación", "¿qué es feedforward?", ["feedforward"]),
    ("electrónica", "¿qué calibre de cable necesito para la batería?", ["wiring", "robot-battery", "connectors-and-wires"]),
    ("electrónica", "el SPARK MAX parpadea, ¿qué significa?", ["spark-max", "status-led", "status-lights"]),
    ("electrónica", "¿cómo cambio el ID de CAN de un controlador?", ["can-", "spark", "hardware-client"]),
    ("electrónica", "no me conecto al robot por wifi", ["network", "radio", "driver-station"]),
    ("electrónica", "¿para qué sirve la power distribution hub?", ["power-distribution", "ion-control", "control-system-hardware", "pdh"]),
    ("mecánica", "¿es mejor usar cadena o banda?", ["chain", "belt", "power-transmission", "sprocket"]),
    ("mecánica", "¿cómo diseño un intake?", ["intake"]),
    ("mecánica", "¿qué material uso para las placas del robot?", ["material", "structure", "machining", "laser"]),
    ("mecánica", "¿cómo evito que se deslice la flecha?", ["shaft", "motion"]),
    ("mecánica", "¿cuánto torque tiene un motor NEO?", ["neo", "motor"]),
]
# Phoenix 6, PathPlanner y Limelight
PRODUCTOS = [
    ("CTRE", "¿cómo configuro el límite de corriente en un TalonFX?", ["current-limits"]),
    ("CTRE", "¿cómo uso Motion Magic?", ["motion-magic"]),
    ("CTRE", "¿qué es el CANivore?", ["canivore"]),
    ("CTRE", "¿cómo calibro el Pigeon 2?", ["pigeon"]),
    ("CTRE", "¿cómo genero el swerve en Tuner X?", ["tuner-swerve"]),
    ("CTRE", "el Talon FX parpadea en rojo y verde, ¿qué significa?", ["talonfx/", "talon-fx-status"]),
    ("CTRE", "¿cómo actualizo el firmware de un Kraken?", ["tuner/"]),
    ("CTRE", "¿cómo uso un CANcoder como sensor remoto del Kraken?", ["remote-sensors"]),
    ("CTRE", "¿cómo ajusto el PID del Talon FX?", ["pid", "closed-loop"]),
    ("PathPlanner", "¿cómo configuro AutoBuilder?", ["build-an-auto"]),
    ("PathPlanner", "¿cómo registro named commands?", ["named-commands"]),
    ("PathPlanner", "¿cómo creo una ruta en el código con PathPlanner?", ["on-the-fly"]),
    ("PathPlanner", "¿cómo evito obstáculos con pathfinding?", ["pathfinding"]),
    ("Limelight", "¿cómo obtengo el tx de la Limelight?", ["limelightlib"]),
    ("Limelight", "¿cómo cambio el pipeline de la Limelight?", ["limelightlib"]),
    ("Limelight", "¿cómo apago los leds de la limelight?", ["limelightlib"]),
]
# Lo que la documentación no cubre: debe reconocerlo.
FUERA = ["¿cuál es la receta del mole poblano?", "¿quién ganó el mundial de fútbol?",
         "¿cuál es la capital de Noruega?", "¿cómo curo una gripe?", "¿cómo lavo una camisa blanca?",
         "¿qué película me recomiendas ver?", "¿cuánto cuesta un boleto de avión a Madrid?",
         "¿cómo entreno a mi perro para que se siente?", "¿cuándo empezó la revolución francesa?",
         "¿cómo hago una declaración de impuestos?"]
# Charla: debe responder el Transformer.
CHARLA = ["hola qué onda", "buenas, cómo va todo", "muchas gracias por la ayuda", "me llamo Esteban",
          "ando medio cansado", "nos vemos mañana", "quién eres tú", "estoy muy feliz hoy",
          "me encanta el café", "jajaja qué risa"]


if __name__ == "__main__":
    import asistente

    buscador = asistente.cargar_buscador()
    for titulo, preguntas in (("Preguntas de ajuste", PREGUNTAS), ("Preguntas nuevas", NUEVAS),
                               ("Phoenix 6, PathPlanner y Limelight", PRODUCTOS)):
        primero, tres, porarea = 0, 0, {}
        print(f"== {titulo}")
        for area, pregunta, correctas in preguntas:
            destino, resultados, _ = asistente.decidir(buscador, pregunta)
            bien = [any(c in f["url"] for c in correctas) for f in resultados]
            ok = destino == "documentos" and any(bien)
            primero += destino == "documentos" and bien[0]
            tres += ok
            a = porarea.setdefault(area, [0, 0])
            a[0] += ok
            a[1] += 1
            if not ok:
                print(f"FALLO [{destino}] {pregunta}")
                for f in resultados:
                    print("      " + f["url"].split("//")[1])
        n = len(preguntas)
        print(f"Página correcta la primera: {primero}/{n}; entre las tres primeras: {tres}/{n}")
        for area, (a, b) in porarea.items():
            print(f"  {area}: {a}/{b}")
    for nombre, lista, esperado in (("Fuera de tema", FUERA, "desconocido"), ("Charla", CHARLA, "charla")):
        # Lo que está fuera de tema también puede ir a la charla, que dice "no lo sé".
        mal = [(q, d) for q in lista if (d := asistente.decidir(buscador, q)[0]) != esperado
               and not (esperado == "desconocido" and d == "charla")]
        print(f"{nombre} reconocido: {len(lista) - len(mal)}/{len(lista)}", *mal, sep="\n  ")
