## Transformar questões em imagens

Este guia explica como gerar imagens de questões (com enunciado e alternativas) a partir de um arquivo JSON, utilizando o script principal `q2img-v2.py`. O pipeline baixa imagens referenciadas, monta um HTML e captura um screenshot em página inteira via Puppeteer.

### Visão geral do fluxo
- Baixar imagens externas ou base64 do enunciado e alternativas para `imagens/`.
- Montar um HTML local substituindo URLs pelas imagens baixadas.
- Tirar uma captura de tela completa do HTML com o Puppeteer, salvando em `screenshots/`.

### Pré‑requisitos
- Python 3.9+ (recomendado 3.10+)
- Node.js 18+ e npm (para usar o Puppeteer)

Instale as dependências mínimas:

```bash
# Dependências Python
python3 -m pip install --upgrade pip
python3 -m pip install requests

# Dependência Node (Puppeteer)
# Dentro do diretório do projeto
npm init -y
npm i puppeteer
```

Observação: o script invoca `node` e `require('puppeteer')` via `node -e`, então o `puppeteer` precisa estar instalado no diretório do projeto (ou resolvível no `NODE_PATH`).

### Estrutura de diretórios (saída)
- `imagens/`: arquivos de imagem baixados do enunciado/alternativas.
- `screenshots/`: imagens finais renderizadas de cada questão (uma por HTML).

### Arquivos relevantes
- `q2img-v2.py`: script principal para gerar as imagens das questões.
- `questions_details_images_url__2025-05-21.json` (exemplo): arquivo de entrada com as questões. Você pode usar qualquer arquivo JSON compatível.

### Formato esperado do JSON (exemplo mínimo)
O script espera uma lista de objetos com a chave `question`. Campos usados:
- `question.statement` (HTML do enunciado)
- `question.statementImages` (lista de URLs ou `data:image/...;base64,...` do enunciado)
- `question.alternatives` (lista de alternativas)
  - `item` (letra, ex.: "A")
  - `itemStatement` (HTML do texto da alternativa)
  - `itemImages` (lista de URLs/base64 da alternativa)
  - `correctAnswer` (booleano, opcional)
- `question.discipline` e `question.subject` (opcionais)
- `settings.payload_extra.question_id` (opcional; se ausente, o script usa um fallback `q{idx}`)

```json
[
  {
    "question": {
      "discipline": "Matemática",
      "subject": "Funções",
      "statement": "<p>Considere a função f(x)=...<\/p>",
      "statementImages": [
        "https://exemplo.com/img/enunciado1.png"
      ],
      "alternatives": [
        {
          "item": "A",
          "itemStatement": "<p>Alternativa A<\/p>",
          "itemImages": [],
          "correctAnswer": false
        },
        {
          "item": "B",
          "itemStatement": "<p>Alternativa B<\/p>",
          "itemImages": ["data:image/png;base64,iVBORw0KGgo..."]
        }
      ]
    },
    "settings": {
      "payload_extra": { "question_id": "ID-123" }
    }
  }
]
```

### Como executar
1) Coloque o arquivo JSON de entrada no diretório do projeto (ex.: `questions_details_images_url__2025-05-21.json` ou `teste.json`).

2) Abra `q2img-v2.py` e ajuste o caminho do arquivo JSON, se necessário:

```python
json_file = 'questions_details_images_url__2025-05-21.json'
# ou
# json_file = 'teste.json'
```

3) Execute o script:

```bash
python3 q2img-v2.py
```

4) Verifique as saídas:
- Imagens baixadas em `imagens/`
- Questões renderizadas em `screenshots/` com nome `questao_{question_id}_fullpage.png`

### Parâmetros e ajustes úteis
- Concorrência: ajuste `NUM_WORKERS` dentro do script (default: até 4).
- Pastas: mude `screenshots_dir` e `imagens_dir` no `main()` se quiser outras pastas.
- Identificador da questão: forneça `settings.payload_extra.question_id` para nomes de arquivos mais estáveis.

### Como o script lida com imagens
- URLs HTTP/HTTPS: tenta baixar normalmente; se 401/403, refaz com headers de navegador e corrige espaços não escapados.
- Data URI base64 (`data:image/...`): decodifica e salva diretamente.
- A imagem final da questão só é gerada se todas as imagens referenciadas (enunciado + alternativas) forem obtidas com sucesso.

### Solução de problemas
- "Cannot find module 'puppeteer'": execute `npm i puppeteer` no diretório do projeto.
- Erros 401/403 ao baixar imagens: o script já tenta repetir com headers; confirme o link de origem e se há bloqueios.
- Character encoding no HTML: o template usa `utf-8`; garanta que o JSON esteja salvo em UTF‑8.
- Base64 inválido: ao final, o script lista `QUESTOES_IMAGEM_BASE64_ERRO` com os `question_id` problemáticos.

### Dica
Para teste rápido, use um JSON pequeno (ex.: `teste.json`) antes de processar lotes grandes.


