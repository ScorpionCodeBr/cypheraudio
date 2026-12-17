; CypherAudio (VOX) — instalador para Windows (NSIS, MUI2, pt-BR).
;
; Instalação por usuário, sem pedir administrador: o programa fica em
; %LOCALAPPDATA%\Programs\CypherAudio e os dados da pessoa (registros
; e estado do tocador) em %LOCALAPPDATA%\CypherAudio. Desinstalar
; remove o programa e os atalhos, mas PRESERVA os dados.
;
; Defines esperados do builder (scripts/build_windows_installer.py):
;   VERSION   versão, ex. 1.0.0
;   PAYLOAD   pasta com os arquivos do aplicativo (app\, python\, .pyw)
;   OUTFILE   caminho do .exe gerado
;   ICON      caminho do vox.ico
;   LICENSE   caminho do arquivo de licença

Unicode True
RequestExecutionLevel user
SetCompressor /SOLID lzma

!ifndef VERSION
  !define VERSION "1.1.0"
!endif

Name "CypherAudio (VOX)"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\CypherAudio"
InstallDirRegKey HKCU "Software\CypherAudio" "InstallLocation"
ShowInstDetails show
ShowUninstDetails show

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING

!define MUI_WELCOMEPAGE_TITLE "Bem-vindo ao VOX, conhecimento que ninguém pode calar"
!define MUI_WELCOMEPAGE_TEXT "Este assistente instala o VOX no seu computador, passo a passo.$\r$\n$\r$\nO VOX é o conhecimento em áudio que mora nos computadores das pessoas, sem servidor de uma grande empresa no meio: você ouve, guarda e passa adiante — e outras pessoas replicam o que você guarda. Ele já vem com uma prateleira inicial de músicas de domínio público para ouvir sem internet.$\r$\n$\r$\nNão precisa ser administrador nem instalar nenhum outro programa: tudo o que o VOX precisa vem dentro deste instalador. Ao final, um ícone do VOX fica na sua área de trabalho.$\r$\n$\r$\nClique em Avançar para continuar."
!define MUI_FINISHPAGE_TITLE "O VOX foi instalado"
!define MUI_FINISHPAGE_TEXT "Pronto! O ícone do VOX está na sua área de trabalho e no menu Iniciar.$\r$\n$\r$\nAo abrir, o VOX aparece na janela própria dele, em português, só na sua máquina — sem virar aba do navegador — e funciona sem internet, com a prateleira inicial já pronta para ouvir, sem nenhum passo seu. Seus dados ficam na sua pasta de usuário; desinstalar o programa um dia não apaga seus dados.$\r$\n$\r$\nConhecimento que ninguém pode calar."
!define MUI_FINISHPAGE_RUN_TEXT "Abrir o VOX agora"
!define MUI_FINISHPAGE_RUN_FUNCTION "AbrirVoxAgora"
!define MUI_UNWELCOMEPAGE_TITLE "Desinstalar o VOX"
!define MUI_UNWELCOMEPAGE_TEXT "Este assistente remove o programa VOX e os atalhos dele.$\r$\n$\r$\nOs seus dados — guardados em %LOCALAPPDATA%\CypherAudio — NÃO serão apagados. Se você instalar o VOX de novo um dia, eles estarão lá esperando.$\r$\n$\r$\nClique em Avançar para continuar."

!include "MUI2.nsh"
!include "FileFunc.nsh"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${LICENSE}"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "PortugueseBR"

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1046 "ProductName" "CypherAudio (VOX)"
VIAddVersionKey /LANG=1046 "FileDescription" "Instalador do VOX, conhecimento que ninguém pode calar"
VIAddVersionKey /LANG=1046 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1046 "ProductVersion" "${VERSION}"


; ------------------------------------------------------------------
; Fechar o VOX em execução antes de gravar por cima dele.
;
; Fechar a janela do VOX não encerra o processo (ele continua
; servindo, e a rede ligada continua ligada), então atualizar ou
; desinstalar "com o VOX fechado" ainda encontrava o pythonw.exe
; do próprio $INSTDIR segurando as .pyd carregadas: diálogo cru
; do NSIS ("Erro ao abrir o arquivo pra gravação"), "Ignorar"
; gerando versão misturada, ou um zumbi rodando depois de
; desinstalar. É a lição já provada no LIV (caso real do
; _bz2.pyd), portada aqui: encerrar antes, só processos cujo
; caminho fica dentro de $INSTDIR — nunca um Python qualquer da
; pessoa, sem reserva genérica por nome/módulo; se algo ainda
; travar um arquivo, explicação em português simples com a
; chance de fechar o VOX e tentar de novo, nunca o diálogo cru
; como caminho comum. Encerrar é seguro: os dados ficam fora de
; $INSTDIR e não são tocados.
Function FecharVoxEmExecucao
  IfFileExists "$INSTDIR\python\pythonw.exe" 0 fim
  DetailPrint "Fechando o VOX, se ele estiver aberto..."
  ; O caminho vai por variável de ambiente: aspas, apóstrofo
  ; ou curingas no nome da pasta da pessoa não quebram o
  ; comando nem alargam o alvo. Só encerra processo cujo
  ; executável fica dentro de $INSTDIR — nunca outro Python
  ; da pessoa (o LIV, por exemplo, também é Python).
  System::Call 'Kernel32::SetEnvironmentVariable(t "VOX_INSTDIR", t "$INSTDIR")i'
  ExecWait 'powershell.exe -NoProfile -NonInteractive -Command "Get-Process -Name pythonw,python -ErrorAction SilentlyContinue | Where-Object { $$_.Path -and $$_.Path.StartsWith($$env:VOX_INSTDIR + [char]92, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force"'
  Sleep 800
  tentar:
  ClearErrors
  FileOpen $9 "$INSTDIR\python\_bz2.pyd" a
  IfErrors travado
  FileClose $9
  Goto fim
  travado:
  IfSilent cancelar
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "O VOX ainda está aberto e segurando os arquivos dele, então a instalação não consegue gravar por cima.$\r$\n$\r$\nFeche a janela do VOX (e qualquer outra janela dele) e clique em Repetir. Seus dados não são tocados.$\r$\n$\r$\nSe preferir, clique em Cancelar, feche o VOX com calma e abra o instalador de novo." IDRETRY tentar
  cancelar:
  Abort "Instalação cancelada: feche o VOX e abra o instalador de novo. Nada foi alterado."
  fim:
FunctionEnd

Function un.FecharVoxEmExecucao
  IfFileExists "$INSTDIR\python\pythonw.exe" 0 fim
  DetailPrint "Fechando o VOX, se ele estiver aberto..."
  ; O caminho vai por variável de ambiente: aspas, apóstrofo
  ; ou curingas no nome da pasta da pessoa não quebram o
  ; comando nem alargam o alvo. Só encerra processo cujo
  ; executável fica dentro de $INSTDIR — nunca outro Python
  ; da pessoa (o LIV, por exemplo, também é Python).
  System::Call 'Kernel32::SetEnvironmentVariable(t "VOX_INSTDIR", t "$INSTDIR")i'
  ExecWait 'powershell.exe -NoProfile -NonInteractive -Command "Get-Process -Name pythonw,python -ErrorAction SilentlyContinue | Where-Object { $$_.Path -and $$_.Path.StartsWith($$env:VOX_INSTDIR + [char]92, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force"'
  Sleep 800
  tentar:
  ClearErrors
  FileOpen $9 "$INSTDIR\python\_bz2.pyd" a
  IfErrors travado
  FileClose $9
  Goto fim
  travado:
  IfSilent cancelar
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "O VOX ainda está aberto e segurando os arquivos dele, então a desinstalação não consegue remover o programa.$\r$\n$\r$\nFeche a janela do VOX e clique em Repetir. Seus dados não serão apagados.$\r$\n$\r$\nSe preferir, clique em Cancelar, feche o VOX com calma e desinstale de novo." IDRETRY tentar
  cancelar:
  Abort "Desinstalação cancelada: feche o VOX e tente de novo. Nada foi removido."
  fim:
FunctionEnd

Section "VOX (obrigatório)" SecMain
  SectionIn RO
  Call FecharVoxEmExecucao
  SetOutPath "$INSTDIR"
  ; Atualização sobre instalação existente: sobrescreve os arquivos do
  ; programa; os dados ficam fora daqui e não são tocados.
  File /r "${PAYLOAD}\*.*"
  File "${ICON}"

  WriteUninstaller "$INSTDIR\Desinstalar.exe"

  ; Atalho sem janela preta: pythonw (sem console) roda o
  ; lançador, que só abre a janela própria do VOX quando o tocador responde
  ; e mostra qualquer erro numa caixa em português.
  CreateShortcut "$DESKTOP\VOX — Áudio.lnk" \
    "$INSTDIR\python\pythonw.exe" '"$INSTDIR\vox_launcher.pyw"' \
    "$INSTDIR\vox.ico" 0
  CreateDirectory "$SMPROGRAMS\CypherAudio (VOX)"
  CreateShortcut "$SMPROGRAMS\CypherAudio (VOX)\VOX — Áudio.lnk" \
    "$INSTDIR\python\pythonw.exe" '"$INSTDIR\vox_launcher.pyw"' \
    "$INSTDIR\vox.ico" 0
  CreateShortcut "$SMPROGRAMS\CypherAudio (VOX)\Desinstalar o VOX.lnk" \
    "$INSTDIR\Desinstalar.exe" "" "$INSTDIR\vox.ico" 0

  WriteRegStr HKCU "Software\CypherAudio" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "DisplayName" "CypherAudio (VOX)"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "DisplayIcon" "$INSTDIR\vox.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "Publisher" "CypherAudio"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "QuietUninstallString" '"$INSTDIR\Desinstalar.exe" /S'
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio" \
    "EstimatedSize" "$0"
SectionEnd

Section "Uninstall"
  Call un.FecharVoxEmExecucao
  Delete "$DESKTOP\VOX — Áudio.lnk"
  RMDir /r "$SMPROGRAMS\CypherAudio (VOX)"
  ; Remove só o programa. Os dados em %LOCALAPPDATA%\CypherAudio
  ; são da pessoa e ficam — dito na primeira página deste assistente.
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\CypherAudio"
  DeleteRegKey HKCU "Software\CypherAudio"
SectionEnd

Function AbrirVoxAgora
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\vox_launcher.pyw"'
FunctionEnd
