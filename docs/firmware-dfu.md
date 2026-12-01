# Protocolo DFU de Swarm II (RE estático)

Documento de investigación. Solo se leyeron binarios y C# decompilado en local; no se envió nada al
dispositivo (ni comandos RACE nuevos, ni modo DFU, ni reinicio). Las direcciones son RVA dentro de
`AirohaHidCoreLib.dll`; la base de imagen es 0x180000000, así que la VA es la base más el RVA (por
ejemplo, `InitializeAirohaSDKEx` es RVA 0x12ea50, VA 0x18012ea50). Cada dato lleva su origen: «visto en DLL
@RVA …», «visto en C#» o «hipótesis».

## Transporte

El transmisor (10f5:224c) y los audífonos (10f5:224e) se hablan por HID. La transferencia FOTA no tiene
comando RACE con nombre en `RaceCommand.cs`: vive dentro de la DLL, que la empaqueta. Visto en C#: el
transporte RACE conocido usa un reporte HID con cabecera de longitud y bandera, trozos de 59 bytes, y
una cabecera RACE de dos bytes seguida de longitud e identificador. La bandera 0x80 indica reenvío a los
audífonos por el transmisor (visto en `tb600.py`). Las respuestas usan los códigos 0x5B y 0x5D.

La DLL también contiene una ruta UART (clase `UartPhy` con puerto y baudios). El C# de FOTA usa solo HID.

## Secuencia

Funciones exportadas confirmadas en la DLL (nombre y RVA). Orden tomado del C#
(`FirmwareUpdateProcess.cs`, `LibControl.cs`).

| Paso | RACE id | Payload | Respuesta esperada | Función DLL (RVA) |
|---|---|---|---|---|
| 1. Iniciar SDK | hipótesis: no confirmado | parámetro con vid, pid, ruta, tipo de conexión, tipo de destino y callback | retorno con handle | `InitializeAirohaSDKEx` @RVA 0x12ea50 |
| 2. Elegir destino | hipótesis: no confirmado | modo: 1 OTA, 6 OTA dual, 0 normal, 4 dual | sin respuesta propia en C# | `SetTargetDeviceEx` @RVA 0x12f8a0 |
| 3. Pedir info DFU | hipótesis: no confirmado | sin payload | `DualQueryFotaInfoTask` / `DualQueryFotaStartInfoTask` (nombres en DLL) | `RequestDFUInfoEx` @RVA 0x12fa00 |
| 4. Leer cabecera del .bin | no es RACE: lectura local | ruta del paquete | categoría de producto, nombre de firmware y versión | `GetDfuBinPackageInfoEx` @RVA 0x12ffa0 |
| 5. Fijar batería | hipótesis: no confirmado | nivel 20 | aceptado o rechazado | `SetBatteryLevelEx` @RVA 0x12edf0 |
| 6. Ruta del agente | hipótesis: no confirmado | ruta del paquete principal | sin respuesta propia en C# | `SetDfuAgentFilepathEx` @RVA 0x12f180 |
| 7. Ruta del socio | hipótesis: no confirmado | cadena vacía | sin respuesta propia en C# | `SetDfuPartnerFilepathEx` @RVA 0x12f4b0 |
| 8. Transferir | hipótesis: no confirmado | trozos del paquete | `PROGRESS` (10000) y estados | `StartDataTransferEx` @RVA 0x12fab0 |
| 9. Reiniciar | hipótesis: no confirmado | 20 | estado 5 del callback | `ApplyNewFirmwareEx` @RVA 0x12fe40 |
| 10. Cerrar | no aplica | sin payload | fin | `CloseAirohaSDKEx` @RVA 0x12a680 |

Visto en DLL: existen también `SetDfuModeEx` @RVA 0x12f0a0 y `SetConnectedDeviceTypeEx`. El C# no los
llama en la ruta de FOTA; no se sabe si la DLL los usa por dentro.

Códigos de mensaje (visto en C#, `MessageID.cs`): PROGRESS 10000 (0x2710), COMMIT 10009 (0x2719),
FOTA_STATUS 10010 (0x271A), INTEGRITY_CHECK_SUCCESS 10011 (0x271B), DFU_SUCCESS 10012 (0x271C),
DFU_FAIL 10013 (0x271D), DFU_USER_CANCEL 10014 (0x271E). Los códigos 20000 y siguientes son para el MCU.

Tipos de conexión y de paquete (visto en C#): conexión HEADSET 0 o DONGLE 2; tipo de paquete HEADSET 0,
EARBUDS 1, DONGLE 2.

## Paquete FOTA

Archivos (visto en disco): `re/swarm/Firmware/STEALTH_600/10F5_224C/61631646/` contiene
`VTB_2242_SPARROW_TX_fota_package_v6_163_1646.bin` (1126242 bytes) y `10F5_224E/61631646/` contiene
`VTB_2244_SPARROW_RX_fota_package_v6_163_1646.bin` (1738720 bytes). Cada carpeta tiene `info.ini`, que
nombra el paquete y el NVkey XML. Versión: 6.163.1646.0.

Relación: el paquete 2242 (transmisor, TX) va con el destino 224C; el 2244 (receptor, RX) va con el 224E.
La numeración 2242/2244 es hipótesis: parece un identificador interno del chip, no el PID USB.

Cabecera: en los dos .bin, los bytes 0x00 a 0x1F no son FF, los bytes 0x20 a 0xFF son relleno FF y los
datos empiezan en 0x100 (visto en disco). La cabecera probablemente ocupa 0x100 bytes (hipótesis). Su
contenido (firma o hash) no está interpretado. Campos que la DLL devuelve (visto en C#, estructura de información del paquete):
categoría de producto (64 bytes), nombre de firmware (64 bytes) y versión (28 bytes). Cómo los extrae la
DLL desde la cabecera es hipótesis; no se llegó a desensamblar esa parte.

## Integridad

Visto en DLL: cadenas de tarea `CheckIntegrityTask`, `ComparePartitionStorageTask` y
`DualComparePartitionStorageTask`; mensajes «Check Integrity fail», «compare Sha 1 mk:», «compare Sha 2 mk:»
y `ERROR_SHA256`. Hipótesis: el dispositivo calcula un SHA-256 de la partición escrita y lo compara con el
del paquete. Quién calcula el hash del lado PC (la DLL o el C#) no se confirmó.

Tamaño de bloque y ventana: la DLL menciona la variable `SLINDING_WINDOW_COUNT` (así escrita en la DLL,
con esa falta de ortografía). Tamaño de bloque y valor de la ventana: no se encontraron; hipótesis
pendiente de desensamblado.

## Reinicio y commit

Visto en C#: el callback con estado 5 llama a aplicar firmware (`ApplyNewFirmwareEx`); el estado 1 es
éxito y el estado 0 con finalización cierra la conexión. Visto en DLL: tarea `CommitTask` y
`DualCommitTask`, mensajes «Commit ok» y «Commit fail», cadena `is_commit is false`, y la función
`cancelFota`. El orden exacto entre commit, verificación y reinicio no está confirmado.

Visto en DLL: cadenas de estado `APP_RESULT_FOTA_NV_SUCCESS` y
`APP_RESULT_FOTA_FILE_SYSTEM_NVKEY_SUCCESS`, y `APP_RESULT_FOTA_FAIL_FILE_SYSTEM_RESTORE`
(fallo con restauración del sistema de archivos).

Retransmisión dongle a audífonos: visto en DLL, las clases `AirohaRelayFotaControl`,
`AirohaLEARelayFotaControl` y `AirohaBtHidFotaControl`, y las tareas `AgentProgramDiffFotaStorageTask` y
`DiffFlashPartitionEraseStorageTask`. Hipótesis: el transmisor reenvía los trozos a los audífonos con la
bandera 0x80. No se verificó en la DLL.

Batería: `SetBatteryLevelEx(20)` pasa un nivel. La DLL tiene las cadenas `BATTERY_LOW` y
`BATTERY_LEVEL_LOW`. Hipótesis: es el mínimo de batería para permitir la actualización. Por confirmar.

Pérdida de socio y reconexión: visto en DLL, `checkReconnectTask()`, `Device_Cancelled_PartnerLoss` y
`DEVICE_CANCELLED_FOTA_AGENT_LOST`. Qué hace el sistema al perder un socio durante la transferencia no
está confirmado.

## Bootloader 0e8d:0003

Visto en `70-tb-stealth600.rules` (línea 5, comentario, y línea 7, regla `e8d/3/*`) y `tb600-usbfix`: el dispositivo puede re-enumerar como
0e8d:0003. Visto en DLL: la cadena «Reenumerate device success with device path» y la función `setDfuMode`.
No aparece la cadena 0e8d ni 0003 en la DLL. Hipótesis: la DLL vuelve a enumerar el dispositivo tras el modo
DFU y no mantiene el id 0e8d:0003 de forma fija. Por confirmar en captura.

## Preguntas para la captura

1. ¿Qué IDs RACE usa la transferencia FOTA? Hipótesis: rango 0x1C00 a 0x1CFF en el SDK de Airoha. No
   confirmado en la DLL; hay que desensamblar las tareas `DualQueryFotaInfoTask`, `DualWriteStateTask` y
   `CommitTask` para leer los identificadores.
2. Son dos capas distintas. Transporte: ¿los trozos HID son de 59 bytes, como en el transporte RACE
   conocido? Hipótesis. Bloque FOTA: ¿cuál es el tamaño de bloque del paquete y cuántos bloques van en
   la ventana (`SLINDING_WINDOW_COUNT`)? Desconocido; es otra capa, no el trozo HID.
3. ¿El hash SHA-256 lo calcula el PC o el dispositivo, y sobre qué bytes del paquete?
4. ¿El nivel 20 de `SetBatteryLevelEx` es un mínimo que el dispositivo exige o un valor informativo?
5. ¿Cuándo el transmisor reenvía a los audífonos con la bandera 0x80, y en qué orden respecto al commit?
6. ¿Se produce 0e8d:0003 en la captura, y en qué paso? ¿Con qué ruta de dispositivo vuelve a aparecer?
7. ¿Qué respuesta devuelve el dispositivo ante una petición de versión antes de transferir?
