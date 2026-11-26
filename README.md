# Organizador de documentos

Aplicação local em Python, com interface em HTML e CSS, para visualizar imagens e PDFs, filtrar documentos por pasta e ordenar por vencimento. Também é possível abrir, baixar, adicionar e corrigir documentos pela interface.

## Como usar

1. No Windows, abra o PowerShell nesta pasta e execute:

   ```powershell
   python app.py
   ```

2. Acesse [http://127.0.0.1:8000](http://127.0.0.1:8000) no navegador.
3. Para encerrar, volte ao PowerShell e pressione `Ctrl+C`.

Na primeira inicialização, os documentos de imagem e PDF que estiverem ao lado do `app.py` são organizados automaticamente em pastas pelo tipo. Por exemplo, documentos de energia vão para `Contas de luz`. Novos arquivos podem ser enviados pelo formulário; imagens e PDFs de até 20 MB são aceitos.

As pastas disponíveis são `Contas de água`, `Contas de luz`, `MEI e DAS`, `Notas fiscais` e `Outros`. Use **Editar** para corrigir o tipo, o preço ou a data; o arquivo será movido para a pasta correspondente. O botão **Exportar Excel** baixa uma planilha `.xlsx` com documento, categoria, preço e vencimento; preços não informados ficam em branco. Datas e preços são mantidos localmente em `metadata.json`; os documentos e esses metadados pessoais não são incluídos no repositório Git.
