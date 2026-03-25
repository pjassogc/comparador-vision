<!-- source=01_informe_tecnico.pdf -->
<!-- tool=docling -->

# 01_informe_tecnico.pdf

# Informe Técnico: Migración de OCR a parsing multimodal

## Área de analítica documental - Sprint 14

Este informe resume la evaluación interna de tres enfoques de extracción documental. Se evaluaron contratos, facturas y escaneos con degradación, midiendo exactitud, latencia y estabilidad estructural de tablas en salida markdown.

### Hallazgos rápidos:

- EasyOCR mantiene buen rendimiento en texto plano.
- Docling mejora jerarquía de títulos y tablas complejas.
- LlamaParse ofrece mayor robustez en layouts irregulares, con coste por página.

#### KPI trimestrales del piloto OCR

<!-- image -->

KPI trimestrales del piloto OCR

| Dataset           |   Páginas |   Tablas | OCR Ruido   |   F1 estructura |
|-------------------|-----------|----------|-------------|-----------------|
| Facturas 2024     |       128 |       46 | Medio       |            0.88 |
| Contratos legales |        74 |       11 | Bajo        |            0.91 |
| Escaneos campo    |        52 |       19 | Alto        |            0.79 |
| Informes I+D      |        39 |       22 | Medio       |            0.86 |

Recomendación: mantener EasyOCR como baseline de bajo coste, usar Docling con VLM local para documentos recurrentes y reservar LlamaParse (vLLM) para casos críticos con alta variabilidad de layout.
