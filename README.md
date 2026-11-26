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

As pastas disponíveis são `Contas de água`, `Contas de luz`, `MEI e DAS`, `Notas fiscais` e `Outros`. Use **Editar** para corrigir o tipo, o preço ou a data; o arquivo será movido para a pasta correspondente. O botão **Exportar Excel** baixa uma planilha `.xlsx` com documento, categoria, preço e vencimento; preços não informados ficam em branco. Datas e preços são mantidos em `metadata.json`; documentos e metadados pessoais não devem ser publicados no Git.

## Publicar no Render

Crie um serviço **Web Service** apontando para este repositório e configure:

- **Runtime:** Python 3
- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `python app.py`

O servidor escuta em `0.0.0.0` e usa a porta da variável `PORT` fornecida pelo Render. O `requirements.txt` existe para o comando de build; o aplicativo usa apenas a biblioteca padrão do Python e não precisa instalar pacotes externos.

O sistema de arquivos de um serviço Render pode ser temporário. Para preservar arquivos enviados e `metadata.json` entre reinicializações e novos deploys, adicione um **Persistent Disk** com ponto de montagem `/var/data` e configure a variável de ambiente `ORGANIZER_DATA_DIR=/var/data`. Sem esse disco, arquivos gravados pelo aplicativo podem ser perdidos ao reiniciar ou publicar uma nova versão.
