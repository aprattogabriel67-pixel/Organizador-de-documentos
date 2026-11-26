import json
import io
import mimetypes
import os
import re
import zipfile
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse
from xml.sax.saxutils import escape


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("ORGANIZER_DATA_DIR", APP_DIR)).expanduser().resolve()
METADATA_FILE = DATA_DIR / "metadata.json"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}
MAX_UPLOAD_SIZE = 20 * 1024 * 1024
FOLDER_BY_TYPE = {
    "Conta de água": "Contas de água",
    "Conta de energia": "Contas de luz",
    "MEI / DAS": "MEI e DAS",
    "Nota fiscal / serviço": "Notas fiscais",
    "Outro": "Outros",
}
DEFAULT_METADATA = {
    "conta-de-agua.jpg": {"type": "Conta de água"},
    "conta-dluz.jpg": {"type": "Conta de energia"},
    "MEI.jpg": {"type": "MEI / DAS"},
    "nota-fiscal.jpg": {"type": "Nota fiscal / serviço"},
}
DOCUMENT_TYPES = [
    "Conta de água",
    "Conta de energia",
    "MEI / DAS",
    "Nota fiscal / serviço",
    "Outro",
]

HTML = r"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Organizador de documentos</title>
  <style>
    :root {
      color-scheme: light;
      font-family: Inter, "Segoe UI", Arial, sans-serif;
      color: #172b26;
      background: #f4f7f5;
      font-synthesis: none;
    }
    * { box-sizing: border-box; }
    body { margin: 0; }
    header {
      padding: 38px max(24px, calc((100% - 1120px) / 2));
      background: #123d32;
      color: white;
    }
    header p { margin: 8px 0 0; color: #d3e6dc; }
    h1 { margin: 0; font-size: clamp(1.65rem, 4vw, 2.3rem); }
    main { max-width: 1120px; margin: 28px auto; padding: 0 20px 48px; }
    .panel {
      padding: 18px; background: white; border: 1px solid #e0e9e3;
      border-radius: 14px; margin-bottom: 20px;
    }
    .panel h2 { margin: 0 0 14px; font-size: 1.1rem; }
    .toolbar {
      display: flex; flex-wrap: wrap; align-items: end; gap: 14px;
      padding: 18px; background: white; border: 1px solid #e0e9e3;
      border-radius: 14px; margin-bottom: 20px;
    }
    label { display: grid; gap: 6px; color: #4b6259; font-size: .85rem; font-weight: 650; }
    select, input {
      min-height: 40px; padding: 8px 10px; border: 1px solid #cbd9d0;
      border-radius: 8px; background: white; color: #172b26; font: inherit;
    }
    .summary { margin-left: auto; color: #587067; font-size: .9rem; }
    .upload-form { display: flex; flex-wrap: wrap; align-items: end; gap: 14px; }
    .upload-form input[type="file"] { max-width: 100%; }
    .export-link { margin-left: auto; }
    .folder { margin-top: 8px; color: #587067; font-size: .8rem; }
    .price { margin: 8px 0 0; color: #4b6259; font-size: .9rem; }
    .pdf-preview {
      display: grid; width: 100%; height: 210px; place-content: center;
      gap: 8px; background: #edf2ee; color: #24543f; text-align: center;
    }
    .pdf-preview strong { font-size: 2rem; }
    .success { color: #17684d !important; }
    #documents { display: grid; grid-template-columns: repeat(auto-fill, minmax(245px, 1fr)); gap: 16px; }
    .card {
      overflow: hidden; background: white; border: 1px solid #e0e9e3;
      border-radius: 14px; box-shadow: 0 4px 16px #18382c0a;
    }
    .preview {
      display: block; width: 100%; height: 210px; padding: 10px;
      background: #edf2ee; object-fit: contain;
    }
    .details { padding: 15px; }
    .title-row { display: flex; align-items: start; justify-content: space-between; gap: 8px; }
    h2 { margin: 0; overflow-wrap: anywhere; font-size: 1rem; }
    .tag { flex: none; padding: 5px 8px; background: #e8f2ec; color: #286044; border-radius: 20px; font-size: .75rem; }
    .due { margin: 13px 0 15px; color: #4b6259; font-size: .92rem; }
    .due strong { color: #172b26; }
    .overdue { color: #a63e32; font-weight: 650; }
    .actions { display: flex; gap: 8px; }
    button, .button {
      display: inline-flex; align-items: center; justify-content: center;
      min-height: 38px; padding: 8px 12px; border: 0; border-radius: 8px;
      background: #17684d; color: white; font: inherit; font-size: .88rem;
      text-decoration: none; cursor: pointer;
    }
    button:hover, .button:hover { background: #10513c; }
    .secondary { background: #e8f0eb; color: #24543f; }
    .secondary:hover { background: #d9e8dd; }
    .empty { grid-column: 1 / -1; padding: 36px; text-align: center; color: #587067; background: white; border-radius: 14px; }
    dialog { width: min(440px, calc(100% - 28px)); border: 0; border-radius: 14px; padding: 22px; box-shadow: 0 20px 70px #0004; }
    dialog::backdrop { background: #10251fcc; }
    dialog h2 { margin-bottom: 18px; }
    dialog form { display: grid; gap: 14px; }
    .dialog-actions { display: flex; justify-content: end; gap: 8px; margin-top: 5px; }
    #message { min-height: 1.25rem; margin: 0; color: #a63e32; font-size: .9rem; }
    @media (max-width: 560px) { .summary { width: 100%; margin-left: 0; } }
  </style>
</head>
<body>
  <header>
    <h1>Organizador de documentos</h1>
    <p>Seus arquivos em ordem de vencimento, com acesso rápido às imagens.</p>
  </header>
  <main>
    <section class="panel">
      <h2>Adicionar documento</h2>
      <form class="upload-form" id="upload-form">
        <label>Arquivo (imagem ou PDF)
          <input id="upload-file" name="file" type="file" accept="image/*,.pdf,application/pdf" required>
        </label>
        <label>Salvar na pasta
          <select id="upload-type" name="type" required></select>
        </label>
        <label>Data de vencimento
          <input id="upload-date" name="due_date" type="date">
        </label>
        <label>Preço (R$)
          <input id="upload-price" name="price" type="number" min="0" step="0.01" placeholder="0,00">
        </label>
        <button type="submit">Adicionar documento</button>
        <p id="upload-message" role="status" aria-live="polite"></p>
      </form>
    </section>
    <section class="toolbar" aria-label="Filtros e ordenação">
      <label>Pasta
        <select id="type-filter"><option value="">Todas as pastas</option></select>
      </label>
      <label>Ordenar por
        <select id="sort-order">
          <option value="asc">Vencimento: mais próximo</option>
          <option value="desc">Vencimento: mais distante</option>
          <option value="type">Tipo de documento</option>
        </select>
      </label>
      <a class="button export-link" href="/api/documentos/exportar.xlsx">Exportar Excel</a>
      <span class="summary" id="summary"></span>
    </section>
    <section id="documents" aria-live="polite"></section>
  </main>
  <dialog id="edit-dialog">
    <form id="edit-form">
      <h2>Editar documento</h2>
      <input id="edit-name" type="hidden">
      <label>Tipo de documento
        <select id="edit-type"></select>
      </label>
      <label>Data de vencimento
        <input id="edit-date" type="date">
      </label>
      <label>Preço (R$)
        <input id="edit-price" type="number" min="0" step="0.01" placeholder="Não informado">
      </label>
      <p id="message" role="alert"></p>
      <div class="dialog-actions">
        <button type="button" class="secondary" id="cancel-edit">Cancelar</button>
        <button type="submit">Salvar</button>
      </div>
    </form>
  </dialog>
  <script>
    const typeFilter = document.querySelector("#type-filter");
    const sortOrder = document.querySelector("#sort-order");
    const documents = document.querySelector("#documents");
    const dialog = document.querySelector("#edit-dialog");
    const typeNames = ["Conta de água", "Conta de energia", "MEI / DAS", "Nota fiscal / serviço", "Outro"];
    const folderNames = {
      "Conta de água": "Contas de água",
      "Conta de energia": "Contas de luz",
      "MEI / DAS": "MEI e DAS",
      "Nota fiscal / serviço": "Notas fiscais",
      "Outro": "Outros"
    };
    let items = [];

    function formatDate(value) {
      if (!value) return "Não informado";
      return new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC" })
        .format(new Date(value + "T00:00:00Z"));
    }
    function formatPrice(value) {
      if (value === null || value === undefined || value === "") return "Não informado";
      return new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })
        .format(Number(value));
    }
    function safeText(value) {
      const span = document.createElement("span");
      span.textContent = value;
      return span.innerHTML;
    }
    function fileUrl(path, download = false) {
      const encodedPath = path.split("/").map(encodeURIComponent).join("/");
      return `/arquivo/${encodedPath}${download ? "?download=1" : ""}`;
    }
    function render() {
      const selectedType = typeFilter.value;
      const order = sortOrder.value;
      let shown = items.filter(item => !selectedType || item.type === selectedType);
      shown.sort((a, b) => {
        if (order === "type") return a.type.localeCompare(b.type, "pt-BR") || a.name.localeCompare(b.name);
        const left = a.due_date || "9999-12-31";
        const right = b.due_date || "9999-12-31";
        return order === "asc" ? left.localeCompare(right) : right.localeCompare(left);
      });
      document.querySelector("#summary").textContent =
        `${shown.length} ${shown.length === 1 ? "documento" : "documentos"}`;
      if (!shown.length) {
        documents.innerHTML = '<div class="empty">Nenhum documento encontrado.</div>';
        return;
      }
      const today = new Date().toISOString().slice(0, 10);
      documents.innerHTML = shown.map(item => {
        const dueClass = item.due_date && item.due_date < today ? "overdue" : "";
        const preview = item.is_image
          ? `<img class="preview" src="${fileUrl(item.path)}" alt="Prévia de ${safeText(item.name)}" loading="lazy">`
          : '<span class="pdf-preview"><strong>PDF</strong><span>Documento em PDF</span></span>';
        return `<article class="card">
          <a href="${fileUrl(item.path)}" target="_blank" rel="noopener" aria-label="Abrir documento: ${safeText(item.name)}">
            ${preview}
          </a>
          <div class="details">
            <div class="title-row">
              <h2>${safeText(item.name)}</h2><span class="tag">${safeText(item.type)}</span>
            </div>
            <p class="due ${dueClass}">Vencimento: <strong>${formatDate(item.due_date)}</strong></p>
            <p class="price">Preço: <strong>${formatPrice(item.price)}</strong></p>
            <p class="folder">Pasta: ${safeText(item.folder)}</p>
            <div class="actions">
              <a class="button" href="${fileUrl(item.path)}" target="_blank" rel="noopener">Abrir</a>
              <a class="button secondary" href="${fileUrl(item.path, true)}">Baixar</a>
              <button class="secondary edit-button" data-path="${safeText(item.path)}">Editar</button>
            </div>
          </div>
        </article>`;
      }).join("");
      documents.querySelectorAll(".edit-button").forEach(button => {
        button.addEventListener("click", () => openEditor(button.dataset.path));
      });
    }
    function fillTypeOptions(select) {
      select.innerHTML = typeNames.map(name => `<option>${safeText(name)}</option>`).join("");
    }
    function openEditor(path) {
      const item = items.find(entry => entry.path === path);
      if (!item) return;
      document.querySelector("#edit-name").value = item.path;
      document.querySelector("#edit-type").value = item.type;
      document.querySelector("#edit-date").value = item.due_date || "";
      document.querySelector("#edit-price").value = item.price || "";
      document.querySelector("#message").textContent = "";
      dialog.showModal();
    }
    async function loadDocuments() {
      const response = await fetch("/api/documentos");
      if (!response.ok) throw new Error("Não foi possível carregar os documentos.");
      items = await response.json();
      const types = [...new Set(items.map(item => item.type))].sort((a, b) => a.localeCompare(b, "pt-BR"));
      typeFilter.innerHTML = '<option value="">Todas as pastas</option>' +
        types.map(type => `<option value="${safeText(type)}">${safeText(folderNames[type] || type)}</option>`).join("");
      render();
    }
    fillTypeOptions(document.querySelector("#edit-type"));
    fillTypeOptions(document.querySelector("#upload-type"));
    typeFilter.addEventListener("change", render);
    sortOrder.addEventListener("change", render);
    document.querySelector("#cancel-edit").addEventListener("click", () => dialog.close());
    document.querySelector("#edit-form").addEventListener("submit", async event => {
      event.preventDefault();
      const path = document.querySelector("#edit-name").value;
      const response = await fetch("/api/documentos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          path,
          type: document.querySelector("#edit-type").value,
          due_date: document.querySelector("#edit-date").value,
          price: document.querySelector("#edit-price").value
        })
      });
      if (!response.ok) {
        document.querySelector("#message").textContent = "Não foi possível salvar. Tente novamente.";
        return;
      }
      dialog.close();
      await loadDocuments();
    });
    document.querySelector("#upload-form").addEventListener("submit", async event => {
      event.preventDefault();
      const form = event.currentTarget;
      const message = document.querySelector("#upload-message");
      const submit = form.querySelector('button[type="submit"]');
      message.textContent = "Adicionando documento...";
      message.classList.remove("success");
      submit.disabled = true;
      try {
        const response = await fetch("/api/documentos", { method: "PUT", body: new FormData(form) });
        if (!response.ok) {
          const result = await response.json();
          throw new Error(result.error || "Não foi possível adicionar o documento.");
        }
        form.reset();
        await loadDocuments();
        message.textContent = "Documento adicionado e organizado na pasta correspondente.";
        message.classList.add("success");
      } catch (error) {
        message.textContent = error.message;
      } finally {
        submit.disabled = false;
      }
    });
    loadDocuments().catch(error => {
      documents.innerHTML = `<div class="empty">${safeText(error.message)}</div>`;
    });
  </script>
</body>
</html>
"""


def load_metadata():
    if not METADATA_FILE.exists():
        return DEFAULT_METADATA.copy()
    try:
        content = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Não foi possível ler {METADATA_FILE.name}: {error}") from error
    return content if isinstance(content, dict) else DEFAULT_METADATA.copy()


def save_metadata(metadata):
    temporary_file = METADATA_FILE.with_suffix(".json.tmp")
    try:
        temporary_file.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary_file.replace(METADATA_FILE)
    except OSError:
        temporary_file.unlink(missing_ok=True)
        raise


def folder_for_type(doc_type):
    return FOLDER_BY_TYPE.get(doc_type, FOLDER_BY_TYPE["Outro"])


def relative_path(path):
    return path.relative_to(DATA_DIR).as_posix()


def unique_destination(folder, filename):
    destination = folder / filename
    if not destination.exists():
        return destination
    source = Path(filename)
    index = 2
    while True:
        destination = folder / f"{source.stem} ({index}){source.suffix}"
        if not destination.exists():
            return destination
        index += 1


def resolve_document_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("Caminho de documento inválido.")
    parts = value.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Caminho de documento inválido.")
    path = DATA_DIR.joinpath(*parts).resolve()
    try:
        path.relative_to(DATA_DIR)
    except ValueError as error:
        raise ValueError("Caminho de documento inválido.") from error
    if path.suffix.lower() not in ALLOWED_EXTENSIONS or not path.is_file():
        raise ValueError("Documento não encontrado.")
    return path


def organize_existing_documents():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    metadata = load_metadata()
    changed = False
    for folder_name in FOLDER_BY_TYPE.values():
        (DATA_DIR / folder_name).mkdir(exist_ok=True)
    for path in DATA_DIR.iterdir():
        if not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
        details = metadata.get(path.name, DEFAULT_METADATA.get(path.name, {}))
        if not isinstance(details, dict):
            details = {}
        doc_type = details.get("type", "Outro")
        if doc_type not in DOCUMENT_TYPES:
            doc_type = "Outro"
        destination = unique_destination(DATA_DIR / folder_for_type(doc_type), path.name)
        path.rename(destination)
        metadata.pop(path.name, None)
        metadata[relative_path(destination)] = {
            "type": doc_type,
            "due_date": details.get("due_date", ""),
        }
        changed = True
    if changed:
        save_metadata(metadata)


def parse_price(value):
    if value in ("", None):
        return ""
    try:
        amount = Decimal(str(value).replace(",", "."))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("Informe um preço válido.") from error
    if not amount.is_finite() or amount < 0:
        raise ValueError("O preço deve ser um valor positivo.")
    rounded = amount.quantize(Decimal("0.01"))
    if rounded != amount:
        raise ValueError("O preço deve ter no máximo duas casas decimais.")
    return format(rounded, ".2f")


def list_documents():
    metadata = load_metadata()
    result = []
    for folder_name in FOLDER_BY_TYPE.values():
        folder = DATA_DIR / folder_name
        for path in folder.iterdir():
            if not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue
            doc_path = relative_path(path)
            details = metadata.get(doc_path, {})
            if not isinstance(details, dict):
                details = {}
            doc_type = details.get("type") or next(
                (key for key, value in FOLDER_BY_TYPE.items() if value == folder_name),
                "Outro",
            )
            result.append({
                "name": path.name,
                "path": doc_path,
                "folder": folder_name,
                "type": doc_type,
                "due_date": details.get("due_date", ""),
                "price": details.get("price", ""),
                "is_image": path.suffix.lower() in IMAGE_EXTENSIONS,
            })
    return sorted(result, key=lambda item: (item["due_date"] or "9999-12-31", item["name"].casefold()))


def excel_cell(reference, value, style=None):
    style_attribute = f' s="{style}"' if style is not None else ""
    if value is None or value == "":
        return f'<c r="{reference}"{style_attribute}/>'
    if isinstance(value, (int, float, Decimal)):
        return f'<c r="{reference}"{style_attribute}><v>{value}</v></c>'
    return (
        f'<c r="{reference}" t="inlineStr"{style_attribute}>'
        f'<is><t xml:space="preserve">{escape(str(value))}</t></is></c>'
    )


def create_documents_workbook(documents):
    rows = [
        ("Documento", "Categoria", "Preço (R$)", "Vencimento"),
        *[
            (
                item["name"],
                item["type"],
                Decimal(item["price"]) if item["price"] else None,
                (date.fromisoformat(item["due_date"]) - date(1899, 12, 30)).days
                if item["due_date"] else None,
            )
            for item in documents
        ],
    ]
    columns = ("A", "B", "C", "D")
    row_xml = []
    for row_number, values in enumerate(rows, start=1):
        cells = []
        for column, value in zip(columns, values):
            style = 1 if row_number == 1 else (2 if column == "C" else 3 if column == "D" else None)
            cells.append(excel_cell(f"{column}{row_number}", value, style))
        row_xml.append(f'<row r="{row_number}">{"".join(cells)}</row>')
    last_row = len(rows)
    worksheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<dimension ref="A1:D{last_row}"/>'
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
        'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        '<cols><col min="1" max="1" width="38" customWidth="1"/>'
        '<col min="2" max="2" width="28" customWidth="1"/>'
        '<col min="3" max="3" width="17" customWidth="1"/>'
        '<col min="4" max="4" width="18" customWidth="1"/></cols>'
        f'<sheetData>{"".join(row_xml)}</sheetData>'
        f'<autoFilter ref="A1:D{last_row}"/>'
        '</worksheet>'
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="2"><numFmt numFmtId="164" formatCode="&quot;R$&quot; #,##0.00"/>'
        '<numFmt numFmtId="165" formatCode="dd/mm/yyyy"/></numFmts>'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF17684D"/>'
        '<bgColor indexed="64"/></patternFill></fill></fills>'
        '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
        '<border><left/><right/><top/><bottom style="thin"><color rgb="FFD9E8DD"/>'
        '</bottom><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'
        '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/>'
        '</cellStyles></styleSheet>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '</Types>'
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Documentos" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    root_relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook_relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )
    workbook_bytes = io.BytesIO()
    with zipfile.ZipFile(workbook_bytes, "w", zipfile.ZIP_DEFLATED) as workbook_file:
        workbook_file.writestr("[Content_Types].xml", content_types)
        workbook_file.writestr("_rels/.rels", root_relationships)
        workbook_file.writestr("xl/workbook.xml", workbook)
        workbook_file.writestr("xl/_rels/workbook.xml.rels", workbook_relationships)
        workbook_file.writestr("xl/styles.xml", styles)
        workbook_file.writestr("xl/worksheets/sheet1.xml", worksheet)
    return workbook_bytes.getvalue()


class OrganizerHandler(BaseHTTPRequestHandler):
    def send_bytes(self, status, content, content_type, disposition=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if disposition:
            self.send_header("Content-Disposition", disposition)
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self.send_bytes(200, HTML.encode("utf-8"), "text/html; charset=utf-8")
        elif parsed.path == "/api/documentos/exportar.xlsx":
            documents = list_documents()
            content = create_documents_workbook(documents)
            self.send_bytes(
                200,
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                'attachment; filename="documentos.xlsx"',
            )
        elif parsed.path == "/api/documentos":
            content = json.dumps(list_documents(), ensure_ascii=False).encode("utf-8")
            self.send_bytes(200, content, "application/json; charset=utf-8")
        elif parsed.path.startswith("/arquivo/"):
            try:
                file_path = resolve_document_path(unquote(parsed.path[len("/arquivo/"):]))
                content = file_path.read_bytes()
            except (OSError, ValueError):
                self.send_error(404)
                return
            content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
            disposition = None
            if parse_qs(parsed.query).get("download") == ["1"]:
                disposition = f'attachment; filename="documento{file_path.suffix.lower()}"; filename*=UTF-8\'\'{quote(file_path.name)}'
            self.send_bytes(200, content, content_type, disposition)
        else:
            self.send_error(404)

    def do_POST(self):
        if urlparse(self.path).path != "/api/documentos":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 4096:
                raise ValueError("Tamanho inválido.")
            data = json.loads(self.rfile.read(length))
            old_path = data.get("path")
            doc_type = data.get("type")
            due_date = data.get("due_date", "")
            if doc_type not in DOCUMENT_TYPES:
                raise ValueError("Documento ou tipo inválido.")
            if due_date:
                date.fromisoformat(due_date)
            price = parse_price(data.get("price", ""))
            source = resolve_document_path(old_path)
            target_folder = DATA_DIR / folder_for_type(doc_type)
            destination = (
                source
                if source.parent == target_folder
                else unique_destination(target_folder, source.name)
            )
            old_key = relative_path(source)
            new_key = relative_path(destination)
            metadata = load_metadata()
            metadata.pop(old_key, None)
            metadata[new_key] = {"type": doc_type, "due_date": due_date, "price": price}
            moved = source != destination
            if moved:
                source.rename(destination)
            try:
                save_metadata(metadata)
            except OSError:
                if moved:
                    destination.rename(source)
                raise
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
            return
        except OSError as error:
            self.send_json(500, {"error": str(error)})
            return
        self.send_json(200, {"ok": True})

    def do_PUT(self):
        if urlparse(self.path).path != "/api/documentos":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_UPLOAD_SIZE + 65536:
                raise ValueError("O arquivo está vazio ou excede o limite de 20 MB.")
            content_type = self.headers.get("Content-Type", "")
            if not content_type.lower().startswith("multipart/form-data;"):
                raise ValueError("Envie o documento usando o formulário de upload.")
            body = self.rfile.read(length)
            message = BytesParser(policy=policy.default).parsebytes(
                f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("ascii") + body
            )
            if not message.is_multipart():
                raise ValueError("Não foi possível ler o formulário de upload.")
            fields = {}
            uploaded_file = None
            for part in message.iter_parts():
                field_name = part.get_param("name", header="content-disposition")
                if field_name == "file":
                    uploaded_file = part
                elif field_name in {"type", "due_date", "price"}:
                    fields[field_name] = part.get_content().strip()
            doc_type = fields.get("type")
            due_date = fields.get("due_date", "")
            price = parse_price(fields.get("price", ""))
            if doc_type not in DOCUMENT_TYPES:
                raise ValueError("Selecione um tipo de documento válido.")
            if due_date:
                date.fromisoformat(due_date)
            if uploaded_file is None or not uploaded_file.get_filename():
                raise ValueError("Selecione um arquivo para adicionar.")
            content = uploaded_file.get_payload(decode=True)
            if not content or len(content) > MAX_UPLOAD_SIZE:
                raise ValueError("O arquivo está vazio ou excede o limite de 20 MB.")
            original_name = uploaded_file.get_filename().replace("\\", "/").rsplit("/", 1)[-1]
            safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", original_name).strip(" .")
            if not safe_name or safe_name in {".", ".."}:
                raise ValueError("O nome do arquivo não é válido.")
            suffix = Path(safe_name).suffix.lower()
            if suffix not in ALLOWED_EXTENSIONS:
                raise ValueError("Formato não permitido. Envie uma imagem ou arquivo PDF.")
            folder = DATA_DIR / folder_for_type(doc_type)
            destination = unique_destination(folder, safe_name)
            destination.write_bytes(content)
            metadata = load_metadata()
            metadata[relative_path(destination)] = {
                "type": doc_type,
                "due_date": due_date,
                "price": price,
            }
            try:
                save_metadata(metadata)
            except OSError:
                destination.unlink(missing_ok=True)
                raise
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
            return
        except OSError as error:
            self.send_json(500, {"error": f"Não foi possível salvar o documento: {error}"})
            return
        self.send_json(201, {"ok": True, "path": relative_path(destination)})

    def send_json(self, status, data):
        content = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_bytes(status, content, "application/json; charset=utf-8")

    def log_message(self, format_string, *args):
        print(f"{self.address_string()} - {format_string % args}")


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    organize_existing_documents()
    print(f"Organizador iniciado em {host}:{port}")
    try:
        ThreadingHTTPServer((host, port), OrganizerHandler).serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
