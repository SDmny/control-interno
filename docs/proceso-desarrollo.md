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
- **Todo lo importante se hace con teclado.** Cada pantalla nueva debe tener atajos y un orden de Tab lógico, y sus pruebas los cubren. Los atajos se listan en un solo lugar, `control_interno/ui/atajos.py`: de ahí sale la ventana de F1 y esta tabla (`python -m control_interno.ui.atajos` la imprime; una prueba revisa que sean iguales). Al presionar y soltar Alt aparecen las pistas por niveles (KeyTips, `ui/widgets/pistas.py`): no hace falta registrar nada, toman la letra subrayada (&) de cada botón o etiqueta.

  <!-- atajos:inicio -->
  | Tecla | Acción | Dónde |
  |---|---|---|
  | Alt (presionar y soltar) | Mostrar las pistas: la letra o número de cada menú, módulo y botón. Esc regresa un nivel; Alt otra vez o un clic las oculta | Todo el programa |
  | F1 | Ver esta lista de atajos | Todo el programa |
  | Ctrl+1 a Ctrl+7 | Ir al módulo: 1 Registro diario, 2 Corte del mes, 3 Concentrado anual, 4 Faltantes, 5 Estado de resultados, 6 Reportes, 7 Importar y exportar | Todo el programa |
  | Ctrl+Tab | Cambiar entre la vista Empresa (Vista general) y la última sucursal | Todo el programa |
  | Ctrl+Shift+Tab | Pasar a la siguiente sucursal | Todo el programa |
  | Alt+letra subrayada | Menús, botones y filtros (Alt+E Empresa, Alt+C Catálogos, Alt+I Cierre, Alt+R Respaldos, Alt+O Configuración, Alt+U Ayuda) | Todo el programa |
  | Alt+E, D | Datos de la empresa (Alt+E, P: perfil del contador) | Todo el programa |
  | Alt+C, S / T / C | Catálogos: sucursales / turnos / cajeros | Todo el programa |
  | Ctrl+B | Respaldos › Respaldar ahora (con la pantalla abierta, respalda) | Todo el programa |
  | Ctrl+, | Configuración (Ctrl+S guarda y aplica, Esc descarta) | Todo el programa |
  | Ctrl+L | Bloquear el programa (pide la contraseña para seguir) | Todo el programa |
  | Enter o S / Esc o N | Ventanas de sí/no: Enter = botón marcado, S = sí, N o Esc = no | Todo el programa |
  | Ctrl+S | Guardar (en el formulario o en la ventana emergente) | Pantallas de captura |
  | Esc | Cancelar o cerrar la ventana emergente sin guardar | Pantallas de captura |
  | Ctrl+N | Nuevo registro | Pantallas de captura |
  | Enter en un campo | Pasar al siguiente campo, como en Excel | Pantallas de captura |
  | Enter / F2 en la tabla | Abrir la fila seleccionada para editar | Pantallas de captura |
  | Supr en la tabla | Eliminar el registro seleccionado (con confirmación; Enter = no) | Pantallas de captura |
  | Ctrl+T | Cambiar entre vista lateral y tabla completa | Registro diario, Faltantes de caja, Estado de resultados |
  | Alt+← / Alt+→ | Mes anterior o siguiente (en Concentrado anual, año) | Registro diario, Corte del mes, Concentrado anual, Faltantes de caja, Estado de resultados, Reportes, Cierre de ejercicio |
  | Ctrl+F | Ir a los filtros | Corte del mes, Concentrado anual, Faltantes de caja, Estado de resultados, Reportes, Cierre de ejercicio |
  | Ctrl+E | Exportar a Excel la vista actual | Corte del mes, Concentrado anual, Faltantes de caja |
  | Espacio en la tabla | Marcar o desmarcar la casilla de las filas seleccionadas | Faltantes de caja |
  | Ctrl+M / Ctrl+Shift+M | Marcar como atendido / por atender | Faltantes de caja |
  | Ctrl+O | Ver el corte de la incidencia en Registro diario | Faltantes de caja |
  | Enter / F2 en el concentrado | Abrir el mes de la celda (o capturar el gasto en la vista de gastos) | Concentrado anual |
  | Ctrl+G o Ctrl+P | Generar el documento | Estado de resultados |
  | Ctrl+R | Restaurar las cifras calculadas | Estado de resultados |
  | Ctrl+G o Ctrl+P | Generar el reporte elegido | Reportes |
  | Ctrl+S / Esc | Guardar o descartar los datos de llenado (Esc dentro de una celda solo cancela esa celda) | Reportes |
  | Enter en una celda de llenado | Guardar la celda y pasar a la siguiente (al final del renglón, al siguiente renglón) | Reportes |
  | Ctrl+N / Supr | Ir al renglón vacío del final / quitar los renglones seleccionados | Reportes |
  | Ctrl+Shift+C | Copiar los renglones del mes anterior a la pestaña actual | Reportes |
  | Ctrl+PgDn / Ctrl+PgUp | Pestaña de llenado siguiente o anterior | Reportes |
  | Ctrl+Shift+G / Ctrl+H | Panel de gráficas / documentos generados (Enter abre el documento) | Reportes |
  | Ctrl+R / Ctrl+Shift+R | Restaurar desde un archivo / el respaldo elegido en la lista | Respaldos |
  | Ctrl+O | Abrir la carpeta del respaldo elegido | Respaldos |
  | Ctrl+Enter | Cerrar hasta el fin del mes elegido | Cierre de ejercicio |
  | Ctrl+S / Esc / Ctrl+Shift+K | Guardar la tarjeta del cursor / descartar / nueva clave de recuperación | Perfil del contador |
  | Enter / Alt+O / Esc | Entrar / ¿Olvidó su contraseña? / regresar del restablecimiento | Acceso |
  | Alt+S o Ctrl+Enter / Alt+A | Siguiente / anterior (Enter pasa de campo en campo; Supr quita una sucursal nueva) | Asistente de primer uso |
  | Ctrl+Shift+C / Ctrl+Shift+S | Copiar / guardar en archivo (Alt+Y = ya la guardé) | Clave de recuperación |
  <!-- atajos:fin -->

  Los botones dicen su atajo en el texto de ayuda (tooltip).

## Cómo correr las pruebas

```
pip install -r requirements-dev.txt
python -m pytest -q
```

En Linux sin escritorio hace falta `libegl1` para las pruebas de pantallas.
