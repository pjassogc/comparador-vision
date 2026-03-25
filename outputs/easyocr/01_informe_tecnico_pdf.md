<!-- source=01_informe_tecnico.pdf -->
<!-- tool=easyocr -->

# 01_informe_tecnico.pdf

## Página 1

Informe Técnico: Migración de OCR a parsing multimodal Área de analítica documental Sprint 14

Este informe resume la evaluación interna de tres enfoques de extracción documental. Se evaluaron contratos; facturas y escaneos con degradación; midiendo exactitud, latencia y estabilidad estructural de tablas en salida markdown.

Hallazgos rápidos: EasyOCR mantiene buen rendimiento en texto plano. Docling mejora jerarquía de títulos y tablas complejas LlamaParse ofrece mayor robustez en layouts irregulares, con coste por página.

KPI trimestrales del piloto OCR

0.95

2.0

0.90

1.8

0.85 1 0.80 0.75

1.6

1.4 9 1.2

0.70

1.0

0.65

0.8

Ene

Feb

Mar

Abr

May

Jun

Dataset Facturas 2024 Contratos legales Escaneos campo Informes I+D

Páginas 128

Tablas 46

OCR Ruido Medio

F1 estructura

0.88

74 52 39

11

Bajo

0.91

19 22

Alto

0.79

Medio

0.86

Recomendación: mantener EasyOCR como baseline de bajo coste; usar Docling con VLM local para documentos recurrentes y reservar LlamaParse (vLLM) para casos críticos con alta variabilidad de layout.
