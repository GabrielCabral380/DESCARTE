# Prompt para Hermes/OpenClaw executar o projeto

Execute este projeto Flask diretamente do repositório GitHub, sem adicionar funções JARVIS.

Tarefas:

1. Clonar ou abrir a pasta do repositório.
2. Verificar Python 3 instalado.
3. Executar `start_windows.bat` no Windows.
4. Validar que o servidor abriu em `http://127.0.0.1:5000`.
5. Confirmar que as pastas foram criadas: `data`, `uploads`, `LAUDOS_GOOGLE_DRIVE`, `BACKUP`, `MIRROR`, `REPORTS`, `ETIQUETAS_AUTO`, `credentials`.
6. Testar cadastro de equipamento.
7. Testar geração de laudo PDF.
8. Confirmar que o laudo foi salvo em `LAUDOS_GOOGLE_DRIVE`.
9. Tentar gerar o mesmo laudo novamente e confirmar que o sistema reutiliza/atualiza, sem duplicar.
10. Testar cadastro de usuário pelo Gabriel sem assinatura e confirmar que funciona.
11. Testar estoque: item, entrada, saída e CSV de saídas.
12. Testar backup ZIP, validação e merge.
13. Testar auditoria e verificação de integridade.
14. Testar cadastro de novo local no formulário de equipamento.
15. Testar remoção de local com Gabriel e bloqueio de remoção para outros usuários.
16. Confirmar que nenhum usuário chamado admin existe no banco.

Não exibir credenciais iniciais em tela, documentação ou logs.


## Validação obrigatória da versão atual

1. Iniciar o projeto pelo `start_windows.bat`.
2. Acessar `/modelos-laudo` e confirmar que `LAUDO TECNICO TI.docx` está disponível/selecionado como modelo padrão.
3. Cadastrar um equipamento descartado com fotos e um local de descarte novo para validar o cadastro automático do local.
4. Gerar o laudo pelo detalhe do equipamento ou por `/relatorios`.
5. Confirmar que o sistema criou, no mesmo processo, um `.docx` e um `.pdf` em `LAUDOS_GOOGLE_DRIVE` usando o layout do arquivo `TEMPLATES/LAUDO TECNICO TI.docx`, com foto, assinatura quando existir e data atualizada.
6. Confirmar que o ZIP baixado contém Word + PDF.
7. Confirmar que uma segunda geração do mesmo equipamento reutiliza/atualiza o registro, sem criar laudo duplicado.


## Validação obrigatória desta versão

1. Executar `python -m py_compile app.py`.
2. Rodar `start_windows.bat`.
3. Entrar com o usuário mestre já configurado, sem expor credencial na interface.
4. Cadastrar equipamentos de teste e gerar laudos em lote por seleção múltipla.
5. Confirmar que cada laudo gera DOCX + PDF usando `TEMPLATES/LAUDO TECNICO TI.docx`.
6. Confirmar que o nome contém data, hora e técnico.
7. Validar estoque: cadastrar item, vincular origem, registrar entrada, saída, ajuste, exportar CSV/Excel/PDF e conferir histórico.
8. Se existir `credentials/google_service_account.json`, confirmar upload dos laudos para o Drive configurado.
