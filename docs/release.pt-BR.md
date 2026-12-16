# Empacotamento de lançamento do VOX

*Conhecimento que ninguém pode calar.* English: [`release.md`](release.md).

## Para quem não é técnico (sem terminal)

1. Baixe o arquivo de lançamento (`cypheraudio-vox-<versão>.zip`) e
   descompacte onde você consiga achar depois.
2. **Windows:** abra a pasta `packaging` e clique duas vezes em
   `VOX-Windows.bat`. Ele encontra o Python para você, sobe o VOX só
   neste computador (127.0.0.1) e abre o navegador. Sem ser
   administrador, sem conta. Se faltar o Python 3.10+, a janela
   explica em português e inglês como instalar, e fica aberta para
   você ler.
3. **Linux/macOS:** clique duas vezes ou execute
   `packaging/VOX-Linux-mac.sh`.
4. **Sem Python nenhum:** abra `packaging/VOX.html` em qualquer
   navegador. É o tocador offline completo em um arquivo único — sons
   de demonstração, seus próprios áudios, capítulos, velocidade,
   marcadores, transcrições — com zero requisições externas.
5. Para fechar o VOX, feche a janela do lançador (ou aperte Ctrl+C nela).

O arquivo pequeno não carrega os ~122 MB de áudio da prateleira de
música; a prateleira toca no site do projeto, e o arquivo `-full`
(`--with-audio`, abaixo) carrega todas as faixas para ouvir totalmente
offline. Cada gravação da prateleira é domínio público pleno ou CC0,
com fonte e licença mostradas no próprio card.

## Conferindo o download

O `SHA256SUMS.txt` vai junto dos arquivos. No Linux/macOS:
`sha256sum -c SHA256SUMS.txt`. No PowerShell do Windows:
`Get-FileHash cypheraudio-vox-<versão>.zip`. O código tem que bater
exatamente com a linha do `SHA256SUMS.txt`; se não bater, não execute —
baixe de novo. Cada arquivo também contém `RELEASE-MANIFEST.json` com
o SHA-256 de cada arquivo dentro dele.

## Gerando o lançamento (reprodutível)

Só biblioteca padrão, sem rede:

```sh
python3 packaging/build_release.py              # dist/*.zip, *.tar.gz, VOX.html, SHA256SUMS.txt
python3 packaging/build_release.py --with-audio # arquivos -full com site/audio
node packaging/verify_site.mjs                 # harness do play na página (emulação com DOM falso)
```

A geração é determinística — entradas ordenadas, datas, permissões e
donos fixos — então gerar duas vezes da mesma árvore produz arquivos
idênticos byte a byte, com o mesmo SHA-256. Qualquer pessoa pode
regenerar e comparar com os códigos publicados.

O arquivo é uma lista de permissão (código, `web/`, páginas do site,
documentos, empacotamento, testes, ferramentas, README/LICENSE). Ele
nunca contém `.git`, caches, `node-data/`, segredos ou dados pessoais.

## Limites honestos

- O lançador Windows é verificado por inspeção e executando o alvo
  Python dele localmente; ele não rodou em um Windows físico neste
  ambiente (emulação, rotulada como tal).
- O tocador de arquivo único não usa service worker, então não se
  instala como aplicativo; a pasta `web/` servida localmente, sim.
- Sem assinatura de instalador: os códigos provam que os bytes batem
  com o lançamento publicado, não quem publicou.
