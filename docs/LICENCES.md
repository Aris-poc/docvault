# Composants tiers et licences

| Composant | Rôle | Licence |
|---|---|---|
| llama.cpp (ggml-org) | Moteur d'inférence local | MIT |
| Ministral 3 3B / 8B / 14B Instruct (Mistral AI) | Modèles de langage (installé par défaut ou au catalogue) | Apache 2.0 |
| Gemma 4 E2B / E4B / 26B A4B (Google) | Modèles de langage | Apache 2.0 |
| Qwen3 4B Instruct 2507, Qwen3 30B A3B Instruct 2507 (Alibaba Qwen) | Modèles de langage (catalogue) | Apache 2.0 |
| Mistral Small 3.2 24B Instruct (Mistral AI) | Modèle de langage (catalogue) | Apache 2.0 |
| bge-m3 (BAAI) | Recherche sémantique | MIT |
| FastAPI, Starlette, Uvicorn, httpx | API web | MIT / BSD |
| pypdf | Outils PDF | BSD-3 |
| pypdfium2 / PDFium | Texte et rendu des pages | Apache 2.0 / BSD-3 |
| NumPy, Pillow | Calcul, images | BSD / MIT-CMU |
| React, react-markdown, remark-gfm, lucide-react | Interface | MIT / ISC |
| Instrument Sans (via @fontsource-variable) | Police de l'interface, incluse dans l'application | SIL Open Font License 1.1 |
| Tailwind CSS, Vite | Construction de l'interface | MIT |
| uv (Astral) | Installation de Python | MIT / Apache 2.0 |
| pikepdf / qpdf | Compression, chiffrement, métadonnées | MPL-2.0 / Apache 2.0 |
| pdfplumber, pdfminer.six | Tableaux, structure du texte | MIT |
| python-docx, openpyxl, python-pptx | Fichiers Word, Excel, PowerPoint | MIT |
| reportlab (+ police Bitstream Vera) | Calques de texte, filigranes, éditeur | BSD / licence Bitstream Vera |
| pyHanko | Signature électronique PAdES | MIT |
| OnnxTR + modèles db_mobilenet_v3_large / crnn_mobilenet_v3_large | OCR | Apache 2.0 |
| ONNX Runtime, OpenCV | Calcul de l'OCR | MIT / Apache 2.0 |
| LibreOffice | Conversions Office et HTML → PDF | MPL-2.0 |
| lessmsi | Extraction de LibreOffice sans installation | MIT |
| Bibliothèques CUDA (NVIDIA, archive « cudart » de llama.cpp) | Accélération GPU NVIDIA | Licence NVIDIA, redistribution encadrée : téléchargées depuis la publication officielle de llama.cpp |

Aucun composant sous licence AGPL (PyMuPDF, Ghostscript) n'est utilisé.

Les modèles du catalogue ne sont pas livrés avec DocVault : ils sont téléchargés depuis Hugging Face à la demande de
l'utilisateur (dépôts `mistralai`, `ggml-org`, `unsloth`). Les modèles utilisés via Ollama, LM Studio ou un autre serveur
relèvent de la licence choisie par l'utilisateur dans ce logiciel.
