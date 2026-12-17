# Empacotamento de lançamento do VOX

*Conhecimento que ninguém pode calar.* English: [`release.md`](release.md).

## Para quem não é técnico (sem terminal)

1. **Windows:** baixe o `CypherAudio-Setup-<versão>.exe` no site do
   projeto (a impressão digital fica ao lado do botão) e siga o
   assistente passo a passo em português. Sem ser administrador, sem
   instalar Python, sem conta: tudo o que o VOX precisa vem dentro do
   instalador, incluindo uma prateleira inicial de 8 faixas de
   domínio público pleno ou CC0. Ele deixa o ícone "VOX — Áudio" na
   área de trabalho e no menu Iniciar; um clique abre o tocador no
   navegador, só neste computador, sem janela preta. Instalar uma
   versão nova por cima preserva seus dados, e desinstalar remove o
   programa e os atalhos, mas preserva sua pasta de dados
   (`%LOCALAPPDATA%\CypherAudio`). O instalador não tem assinatura
   paga, então o SmartScreen pode avisar na primeira vez ("Mais
   informações" → "Executar assim mesmo"); a impressão digital
   impressa confere os bytes exatos.
2. **Linux/macOS:** baixe o arquivo de lançamento
   (`cypheraudio-vox-<versão>.zip`), descompacte e clique duas vezes
   ou execute `packaging/VOX-Linux-mac.sh`.
3. **Sem Python nenhum:** abra `packaging/VOX.html` em qualquer
   navegador. É o tocador offline completo em um arquivo único — sons
   de demonstração, seus próprios áudios, capítulos, velocidade,
   marcadores, transcrições — com zero requisições externas.
4. Para fechar o VOX no Windows, feche a aba do navegador; o tocador
   continua rodando quietinho para o próximo clique no ícone. No
   Linux/macOS, feche a janela do lançador (ou aperte Ctrl+C nela).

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

- O instalador Windows e o lançador sem janela são verificados pela
  suíte de testes, executando o conteúdo exato localmente como
  usuário e compilando o assistente com NSIS; eles não rodaram em um
  Windows físico neste ambiente (emulação, rotulada como tal). Gerar
  o instalador pede NSIS (`makensis`, 3.x):
  `python3 scripts/build_windows_installer.py`. O motor embutido é o
  Python 3.12.10 amd64 embeddable oficial, fixado por SHA-256.
- O tocador de arquivo único não usa service worker, então não se
  instala como aplicativo; a pasta `web/` servida localmente, sim.
- Sem assinatura de instalador: os códigos provam que os bytes batem
  com o lançamento publicado, não quem publicou.
