# Proceso de desarrollo

Cómo se trabaja en este repo. Es un proceso ligero, pero sigue los mismos pasos que un equipo profesional.

## De la ERS al código

1. **Elegir el bloque.** El orden está en [seguimiento-rf.md](seguimiento-rf.md). Un bloque es un grupo de RF que se puede entregar y probar junto.
2. **Criterios de aceptación.** Antes de programar se escriben, sacados de la ERS: secuencia de operaciones, validaciones, situaciones anormales y mensajes. Cada criterio debe poder comprobarse con un sí o un no.
3. **Rama.** Una rama por bloque, desde `main` actualizado.
4. **Programar por capas.** Primero la lógica sin Qt (`repos`, `servicios`, `importacion`, `informes`) con sus pruebas; después la pantalla, siguiendo el patrón de `ui/modulos/base.py`.
5. **Pruebas.** Cada criterio de aceptación tiene al menos una prueba automática. Las pantallas se prueban sin ventana (`QT_QPA_PLATFORM=offscreen`) llamando a sus métodos como lo haría el contador.
6. **Pull request.** Lleva: qué RF cubre, los criterios de aceptación marcados, cómo probarlo a mano, qué quedó fuera y la tabla de seguimiento actualizada.
7. **Revisión y prueba manual.** Se revisa el código y se siguen los pasos de prueba manual con datos reales (los Excel del cliente, que no se suben al repo).
8. **Fusionar** cuando todo pasa. Si aparece un error después, se abre otro PR pequeño; no se reescribe la historia de `main`.

## Reglas que no cambian

- Montos en centavos (enteros).
- Colores solo en `ui/tema.py` y `ui/estilos.qss`.
- Cambios a la base solo con una migración nueva numerada en `db/migraciones`.
- Mensajes al usuario tomados de la ERS cuando la ERS los da.
- Los archivos reales del cliente no se suben al repo; las pruebas usan libros pequeños con el mismo formato.

## Cómo correr las pruebas

```
pip install -r requirements-dev.txt
python -m pytest -q
```

En Linux sin escritorio hace falta `libegl1` para las pruebas de pantallas.
