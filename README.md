# LegacyForge

LegacyForge es un repositorio independiente de metadatos para versiones antiguas de Minecraft Forge. Descubre, normaliza, valida y publica metadatos legibles por máquina para versiones de Forge destinadas a versiones de Minecraft anteriores a 1.8.

El repositorio no implementa comportamiento de launcher. No descarga Minecraft, no instala Forge, no modifica archivos JAR y no inicia el juego. Su única responsabilidad es producir metadatos deterministas que cualquier launcher o herramienta pueda consumir.

## Alcance

Versiones de Minecraft soportadas:

- 1.1
- 1.2.x
- 1.3.x
- 1.4.x
- 1.5.x
- 1.6.x
- 1.7.x

Minecraft 1.8 y versiones posteriores quedan excluidas intencionalmente. Las versiones preliminares de Minecraft también quedan excluidas. Las versiones de Forge se descubren desde los listados oficiales de versiones/Maven de Forge, por lo que las compilaciones antiguas, las compilaciones de rama y las compilaciones cuya versión objetivo de Minecraft difiere del nombre del artefacto se representan cuando resulta verificable.

El índice generado actualmente contiene 1.115 compilaciones publicadas de Forge y 6 compilaciones descubiertas que no pueden publicarse de forma segura:

| Compilación | Estado | Motivo |
| --- | --- | --- |
| 1.6.1-8.9.0.749 | incomplete | El archivo universal solo contiene librerías; no existe metadatos de lanzamiento oficiales |
| 1.6.1-8.9.0.751 | incomplete | El archivo universal solo contiene librerías; no existe metadatos de lanzamiento oficiales |
| 1.6.4-9.11.1.960 | artifact-missing | No hay artefacto universal ni de cliente disponible |
| 1.6.4-9.11.1.961 | artifact-missing | No hay artefacto universal ni de cliente disponible |
| 1.6.4-9.11.1.963 | artifact-missing | No hay artefacto universal ni de cliente disponible |
| 1.6.4-9.11.1.964 | artifact-missing | No hay artefacto universal ni de cliente disponible |

Estas compilaciones permanecen visibles en el índice del componente dentro de `discovered`, de modo que los consumidores puedan distinguir entre "no publicado" y "no existe en upstream".

## Estructura del repositorio

```text
LegacyForge/
├── .github/workflows/     Workflows de validación, actualización y despliegue estático
├── generator/legacyforge/ Generador y validador de metadatos (Python, biblioteca estándar)
├── upstream/              Ubicaciones fijadas de las fuentes upstream
├── overrides/             Correcciones declarativas y datos históricos de librerías FML
├── schemas/               Esquemas JSON versionados
├── meta/                  Metadatos estáticos generados
│   ├── index.json
│   └── net.minecraftforge/
│       ├── index.json
│       └── versions/
├── tests/                 Pruebas unitarias, validación del repositorio y fixtures reales
├── LICENSE
└── README.md
```

La caché generada no se versiona. Se almacena en `.cache/` y Git la ignora.

## Modelo de metadatos

El índice global enumera los componentes. El índice del componente Forge enumera cada compilación publicada y cada compilación descubierta. Los manifiestos se identifican por su versión Maven completa, de modo que las compilaciones de rama y las colisiones entre versiones de Minecraft tengan rutas estables.

```text
meta/index.json
meta/net.minecraftforge/index.json
meta/net.minecraftforge/versions/<mavenVersion>.json
```

Campos de ejemplo de un manifiesto:

- `formatVersion`, `uid`, `name`, `version`, `mavenVersion`, `branch`
- `minecraft`, `releaseTime`, `installMethod`
- `requires`
- `mainClass`, `tweakers`, `minecraftArguments`, `jvmArguments`
- `libraries`, `fmlLibraries`
- `installer`, `jarMods`
- `java`
- `compatibility`
- `provenance`

Métodos de instalación:

- `installer`: un instalador upstream y `install_profile.json` proporcionan el perfil de lanzamiento y la librería universal de Forge.
- `jar-mod`: el archivo de Forge se combina con el JAR del cliente vanilla. Esto cubre la era anterior a los instaladores y Forge 1.5.2. Cuando existe un perfil de instalación oficial, sus campos de lanzamiento y librerías se siguen utilizando; la coordenada rota de la librería principal de Forge se sustituye por el jar mod real.

Los jar mods incluyen metadatos explícitos de aplicación en lugar de instrucciones ejecutables:

```json
{
  "name": "net.minecraftforge:forge:1.4.7-6.6.2.534:universal:zip",
  "order": 0,
  "install": {
    "metaInf": "exclude",
    "duplicates": "replace"
  }
}
```

Los metadatos nunca contienen comandos de shell, scripts, procesadores ni código ejecutable.

El índice del componente también registra, para cada manifiesto publicado:

- `path`
- `size`
- `sha256` del propio manifiesto
- indicadores `recommended` y `latest` derivados de las promociones oficiales de Forge
- `compatibility.metadata` y `compatibility.launchTested`

`compatibility.launchTested` vale `false` salvo que una compilación haya sido verificada mediante una prueba externa. Generar un manifiesto válido no se considera prueba de compatibilidad efectiva.

## Fuentes upstream

Las ubicaciones fijadas de las fuentes se registran en `upstream/sources.json`:

- `https://files.minecraftforge.net/net/minecraftforge/forge/maven-metadata.json`
- `https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json`
- `https://files.minecraftforge.net/net/minecraftforge/forge/<version>/meta.json`
- `https://piston-meta.mojang.com/mc/game/version_manifest_v2.json`
- `https://maven.minecraftforge.net/`
- `https://libraries.minecraft.net/`

Los artefactos históricos de tiempo de ejecución de FML se registran en `overrides/fml/libraries.json`. La mayoría está disponible en repositorios Maven oficiales. Algunos artefactos históricos solo están disponibles en el espejo FML de Prism Launcher porque sus hosts originales de Forge ya no existen. Cada entrada registra su URL upstream, el SHA-1 esperado y su procedencia. El generador descarga y verifica cada artefacto FML antes de publicar un manifiesto que lo referencie.

Las entradas de procedencia distinguen:

- `upstream`: datos o artefactos tomados directamente de una fuente upstream
- `derived`: datos normalizados calculados a partir de un artefacto upstream, como las marcas de tiempo de un ZIP
- `historical`: artefactos FML antiguos recuperados desde un espejo histórico

No se inventa ninguna URL de artefacto, checksum, dependencia ni afirmación de compatibilidad.

## Overrides

Las correcciones específicas de versión viven en `overrides/*.json`. Cada corrección requiere:

- un `id` único
- una o varias versiones Maven exactas
- una operación
- un `reason`
- una `source` verificable

Las operaciones soportadas incluyen `set`, `remove`, `append`, `addLibraries`, `removeLibraries`, `replaceLibraries`, `addJarMods`, `removeJarMods` y `setMinecraft`.

La corrección actual asigna las compilaciones de Forge `4.0.0.172` a `4.0.0.187` a Minecraft 1.3.1. El changelog de la compilación `4.0.0.188` indica que es la primera actualizada a Minecraft 1.3.2, por lo que las compilaciones anteriores se corrigen respecto a la agrupación upstream bajo 1.3.2.

Los overrides son datos, no excepciones del generador. Añadir una nueva corrección no debería requerir editar código Python.

## Generación

Requisitos: Python 3.12 o superior. El generador usa únicamente la biblioteca estándar de Python.

```bash
PYTHONPATH=generator python -m legacyforge generate --jobs 8
```

Opciones útiles:

```text
--meta <directory>               Directorio de salida (por defecto: meta)
--cache <directory>              Caché HTTP/ZIP (por defecto: .cache)
--jobs <count>                   Trabajadores concurrentes de descarga
--only <maven-or-short-version>  Procesa versiones seleccionadas para diagnóstico
--dry-run                        Genera metadatos sin escribirlos
--accept-artifact-changes        Permite cambiar el hash de un artefacto registrado
--accept-removals                Permite eliminar un manifiesto existente
```

El generador:

1. Descubre todas las versiones de Forge dentro del alcance.
2. Lee los clasificadores disponibles para cada compilación.
3. Lee los perfiles de instalación directamente desde los directorios centrales de ZIP remotos mediante peticiones HTTP por rangos, sin ejecutar instaladores.
4. Lee marcas de tiempo de ZIP legacy e información de META-INF sin descargar archivos completos.
5. Normaliza librerías, campos de lanzamiento, tweakers, metadatos de Java y dependencias FML.
6. Aplica overrides declarativos.
7. Detecta hashes de artefactos modificados o eliminados antes de escribir.
8. Escribe únicamente los archivos cuyo contenido cambió.
9. Valida el repositorio completo.

Los checksums SHA-1 de los sidecars de artefactos se refrescan en cada actualización. Cuando no existe sidecar, el artefacto se descarga con un límite de tamaño y se calculan su SHA-1 y SHA-256. Las descargas y los miembros descomprimidos tienen límites de tamaño. La lectura de ZIP remotos aplica comprobaciones CRC y rechaza archivos no soportados o malformados.

## Validación

```bash
PYTHONPATH=generator python -m legacyforge validate
```

La validación comprueba:

- esquemas JSON del índice global, el índice del componente y los manifiestos
- serialización determinista de cada archivo JSON
- hashes y tamaños de índices/manifiestos
- versiones duplicadas de componentes
- referencias entre manifiestos y manifiestos huérfanos
- alcance de versiones de Minecraft
- campos obligatorios y consistencia de dependencias
- URLs exclusivamente HTTPS
- formatos de checksums
- consistencia del método de instalación
- presencia de procedencia
- versiones descubiertas y colisiones

El workflow de despliegue no publica metadatos inválidos.

## Pruebas

```bash
PYTHONPATH=generator python -m unittest discover -s tests -v
```

Las pruebas cubren formatos históricos de versiones, perfiles de instalación de Forge 1.5.2 y 1.7.10, la distinción temprana entre 1.3.1 y 1.3.2, overrides, checksums de índices, validación de esquemas, análisis de ZIP remotos, detección de cambios de hash de artefactos y validación de los metadatos versionados.

## Distribución estática

Los metadatos se distribuyen como JSON estático. No se requiere backend ni API dinámica.

GitHub Raw:

```text
https://raw.githubusercontent.com/CubicLauncherDevs/LegacyForge/main/meta/index.json
https://raw.githubusercontent.com/CubicLauncherDevs/LegacyForge/main/meta/net.minecraftforge/index.json
https://raw.githubusercontent.com/CubicLauncherDevs/LegacyForge/main/meta/net.minecraftforge/versions/<mavenVersion>.json
```

GitHub Pages, cuando está habilitado para este repositorio:

```text
https://cubiclauncherdevs.github.io/LegacyForge/index.json
https://cubiclauncherdevs.github.io/LegacyForge/net.minecraftforge/index.json
https://cubiclauncherdevs.github.io/LegacyForge/net.minecraftforge/versions/<mavenVersion>.json
```

El workflow `pages.yml` despliega únicamente `meta/` desde `main`, después de la validación. Todas las rutas son estables y aptas para caché.

## Automatización

- `validate.yml` se ejecuta en pull requests y en pushes a `main`. Valida esquemas, referencias, checksums, determinismo y pruebas unitarias.
- `update.yml` se ejecuta semanalmente y bajo demanda. Regenera metadatos, los valida y abre un pull request solo cuando hay archivos modificados. Los cambios inesperados de hash de artefactos o las eliminaciones de manifiestos hacen fallar el trabajo en lugar de publicar nuevos hashes silenciosamente.
- `pages.yml` publica en GitHub Pages los metadatos validados desde `main`.

## Notas históricas y limitaciones

- Forge 1.5.2 tiene un instalador oficial, pero su perfil de instalación referencia un artefacto de Forge que no está publicado. LegacyForge lo representa como jar mod y usa el perfil oficial solo para los campos de lanzamiento y las librerías.
- Las compilaciones de Forge para Minecraft 1.3 a 1.5.1 usan un mecanismo de relanzamiento FML anterior a LaunchWrapper. No existe un `mainClass` ni una clase tweak oficial en esos artefactos, por lo que LegacyForge no los inventa. Esos manifiestos publican únicamente jar mods y librerías FML verificadas.
- Las compilaciones de Forge 1.6.1 `8.9.0.749` y `8.9.0.751` contienen archivos universales de tipo librería sin un perfil de instalación oficial. Permanecen sin publicar hasta que se encuentre un perfil de lanzamiento verificable.
- Cuatro compilaciones de Forge 1.6.4 tienen sidecars pero no tienen artefacto universal ni de cliente publicado. Permanecen en `discovered`.
- Los metadatos de Java se incluyen solo cuando el manifiesto de versiones de Mojang los proporciona. Las versiones antiguas sin ese campo lo omiten en lugar de adivinarlo.
- Los checksums históricos de FML provienen de los propios artefactos históricos. Cuando una copia oficial de Maven difiere de la compilación histórica de FML (por ejemplo, `asm-all-4.0`), se usa el espejo histórico verificado.
- No se ha probado la compatibilidad efectiva en el juego para todas las compilaciones. `launchTested` permanece en `false`.

## Contribuir

1. Añade o actualiza metadatos cambiando overrides declarativos o el generador, no editando a mano los manifiestos generados.
2. Cada override debe incluir una fuente verificable y un motivo claro.
3. Ejecuta la generación y la validación.
4. Ejecuta la suite de pruebas.
5. Abre un pull request describiendo la corrección y su evidencia.

No edites manualmente los archivos bajo `meta/`. Son artefactos generados.

## Licencia

LegacyForge está licenciado bajo GPL-3.0; consulta `LICENSE`. Los metadatos, artefactos y recursos históricos upstream siguen sujetos a sus respectivas licencias y atribuciones. LegacyForge no redistribuye archivos de Minecraft, binarios de Forge ni otros artefactos propietarios.
