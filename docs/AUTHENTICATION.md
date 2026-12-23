# Autenticação e autorização do Sistema AP

## Estado atual

A autenticação usa um adapter de identidade. Neste ambiente (inclusive DemoDay Final, conforme decisão do HC em 18/12), o adapter ativo é `MockIdentityProvider`, restrito a `development`, `test` e `testing`. Use as identidades fictícias da tela de login com a senha `demo` (`admin/admin` mantido por compatibilidade de desenvolvimento). Não use dados nem credenciais reais.

A autorização vem do cadastro local SQLite (`usuario`, `perfil` e `usuario_perfil`). O login só emite token se a identidade autenticada também estiver cadastrada e ativa localmente. As permissões são calculadas no backend a partir dos perfis ativos; cada dependência `exigir_permissao(...)` ou `exigir_alguma_permissao(...)` consulta novamente o cadastro antes de autorizar uma operação. O conteúdo de grupos ou perfis enviado pelo cliente ou pelo provedor não concede permissões.

Ao iniciar com o adapter mock, identidades fictícias são cadastradas uma vez para desenvolvimento (`src/auth/user_registry.py`). Alterações locais de status e perfis existentes não são sobrescritas pela carga inicial. A identidade `sem-perfil` autentica, vê a tela informativa em `/` ("Conta sem perfil de setor atribuído") sem busca global nem itens de menu, e recebe HTTP `403` em todos os endpoints protegidos.

`src/auth/authorization.py` define os 9 códigos de perfil, o catálogo de permissões e a união explícita para múltiplos perfis (`recepcao-coordenacao` = `RECEPCIONISTA` + `COORDENACAO_ADMINISTRADOR`). A migration `e24bc68129ad_add_local_user_profiles.py` cria as tabelas do cadastro. Execute `alembic upgrade head` para aplicar as migrations em uma instalação persistente.

## Regras críticas de segregação (HC-UFPE)

- **Aprovação/revisão de parecer (`microscopia:revisar_parecer`, D-002):** exclusiva de `PATOLOGISTA_PRECEPTOR`. Nenhum outro perfil — incluindo `COORDENACAO_ADMINISTRADOR` — aprova ou libera laudo.
- **Máscaras de texto (`mascaras:gerenciar`) e Catálogos técnicos (`ihq:gerenciar_catalogos`, IHQ-D09):** exclusivos de `COORDENACAO_ADMINISTRADOR`.
- **Documentos clínicos (`/api/ap/documentos/*`, `documentos:consultar`):** restritos a `TECNICO_IHQ`, `MEDICO_RESIDENTE`, `PATOLOGISTA_PRECEPTOR` e `COORDENACAO_ADMINISTRADOR`. `RECEPCIONISTA` e `TECNICO_ARQUIVO` recebem `403`.
- **Cancelamento administrativo (`casos:cancelar`), Designação de patologista (`casos:designar_patologista`), Painel da Coordenação (`painel:consultar`), Auditoria (`auditoria:consultar`) e Segurança (`seguranca:gerenciar`):** exclusivos de `COORDENACAO_ADMINISTRADOR`.
- **Laudo final na ficha impressa (`ficha:imprimir_laudo`):** concedido apenas a `TECNICO_ARQUIVO` e `COORDENACAO_ADMINISTRADOR`.

## Matriz consolidada — Perfil × Telas × Ações × Permissões

| Perfil (usuário mock) | Rota inicial | Telas visíveis no menu | Ações permitidas | Permissões (`src/auth/authorization.py`) |
| :--- | :--- | :--- | :--- | :--- |
| **`RECEPCIONISTA`** (`recepcionista`) | `/recepcao` | Recepção de amostras, Devoluções, Consulta de casos | Receber solicitações/amostras e vincular IHQ; registrar não conformidade/devolução; alterar situação de devoluções; acionar plantão; consultar casos (sem cancelar caso/IHQ nem baixar PDFs em `/api/ap/documentos/*`). | `casos:consultar`, `recepcao:receber`, `recepcao:registrar_nao_conformidade`, `recepcao:acionar_plantao`, `devolucoes:consultar`, `devolucoes:alterar_situacao` |
| **`PROFISSIONAL_MACROSCOPIA`** (`macroscopia`) | `/macroscopia` | Fila da Macroscopia, Consulta de casos | Assumir e registrar macroscopia (rascunho, cassetes, máscaras ativas, conclusão); corrigir laudo macroscópico; rejeitar/registrar não conformidade na bancada; acionar plantão; consultar casos. | `casos:consultar`, `recepcao:registrar_nao_conformidade`, `recepcao:acionar_plantao`, `macroscopia:registrar`, `macroscopia:concluir`, `macroscopia:corrigir_laudo` |
| **`TECNICO_PROCESSAMENTO`** (`processamento`) | `/processamento` | Fila do Processamento, Consulta de casos | Assumir caso HP; confirmar/ajustar rota e observações técnicas; gerar/criar/remover lâminas; concluir e encaminhar à Microscopia; rejeitar ou retornar por erro à Macroscopia; acionar plantão; consultar casos. | `casos:consultar`, `recepcao:registrar_nao_conformidade`, `recepcao:acionar_plantao`, `processamento:registrar`, `processamento:concluir` |
| **`TECNICO_IHQ`** (`ihq`) | `/ihq` | Fila da IHQ, Consulta de casos | Assumir `IH-XXXX/26`; criar/editar/concluir rodadas internas; enviar rodada externa e anexar PDF de retorno; abrir/baixar PDFs clínicos; concluir etapa técnica; rejeitar/interromper apenas a IHQ; acionar plantão; consultar casos. | `casos:consultar`, `recepcao:registrar_nao_conformidade`, `recepcao:acionar_plantao`, `ihq:registrar`, `ihq:concluir`, `documentos:consultar` |
| **`MEDICO_RESIDENTE`** (`residente`) | `/microscopia` | Fila da Macroscopia, Fila da Microscopia, Consulta de casos | Operar Macroscopia (registrar, concluir, corrigir laudo) e solicitar revisão da peça; consultar fila da Microscopia; salvar rascunho e enviar parecer preliminar; abrir/baixar PDFs clínicos; registrar não conformidade; acionar plantão; consultar casos. | `casos:consultar`, `microscopia:consultar`, `microscopia:registrar_parecer`, `documentos:consultar`, `recepcao:registrar_nao_conformidade`, `recepcao:acionar_plantao`, `macroscopia:registrar`, `macroscopia:concluir`, `macroscopia:corrigir_laudo`, `macroscopia:solicitar_revisao` |
| **`PATOLOGISTA_PRECEPTOR`** (`patologista`) | `/aprovacao` | Fila da Microscopia, Fila de aprovação, Consulta de casos | Revisar, devolver e **aprovar parecer** (exclusivo, D-002); corrigir laudo macroscópico; solicitar revisão da peça; abrir/baixar PDFs clínicos; registrar não conformidade; acionar plantão; consultar casos. | `casos:consultar`, `microscopia:consultar`, `microscopia:revisar_parecer`, `documentos:consultar`, `recepcao:registrar_nao_conformidade`, `recepcao:acionar_plantao`, `macroscopia:corrigir_laudo`, `macroscopia:solicitar_revisao` |
| **`CITOTECNICO`** (`citotecnico`) | `/casos` | Consulta de casos | Consulta somente leitura de casos e detalhe (permissões específicas de citotécnica pendentes de validação SAP). | `casos:consultar` |
| **`TECNICO_ARQUIVO`** (`arquivo`) | `/casos` | Consulta de casos | Consultar casos e imprimir ficha com página de laudo final (`ficha:imprimir_laudo`). Recebe `403` em `/api/ap/documentos/*` e em todas as bancadas. | `casos:consultar`, `ficha:imprimir_laudo` |
| **`COORDENACAO_ADMINISTRADOR`** (`admin`) | `/casos` | Devoluções, Fila da Microscopia, Consulta de casos, Máscaras de texto, Catálogos técnicos, Painel da Coordenação *(seção Gestão)* | Consultar casos, devoluções, auditoria, painel e fila da Microscopia (somente leitura); **designar ou alterar patologista responsável em qualquer etapa ativa**; gerenciar máscaras e catálogos técnicos (Anticorpos e Colorações Especiais); cancelar casos/solicitações/IHQ; imprimir laudo na ficha; abrir/baixar PDFs clínicos; acionar plantão. **Não aprova nem libera laudo.** | `casos:consultar`, `casos:designar_patologista`, `mascaras:gerenciar`, `ihq:gerenciar_catalogos`, `documentos:consultar`, `microscopia:consultar`, `recepcao:acionar_plantao`, `casos:cancelar`, `devolucoes:consultar`, `devolucoes:alterar_situacao`, `seguranca:gerenciar`, `auditoria:consultar`, `painel:consultar`, `ficha:imprimir_laudo` |
| **Múltiplos perfis** (`recepcao-coordenacao`) | `/recepcao` | União de `RECEPCIONISTA` + `COORDENACAO_ADMINISTRADOR` | União das permissões dos dois perfis (ainda **sem** `microscopia:revisar_parecer`). | União de `RECEPCIONISTA` ∪ `COORDENACAO_ADMINISTRADOR` |
| **Sem perfil** (`sem-perfil`) | `/` | Nenhum item no menu e sem busca global | Tela informativa em `/` com botão "Sair"; recebe `403` em todas as APIs de dados. | `[]` |

## Integração institucional

Não há adapter institucional AD/LDAP, SSO ou OIDC nesta versão. `AUTH_PROVIDER=mock` é proibido em produção, e o startup falha se um provedor institucional ainda não implementado for selecionado. A configuração e o protocolo institucionais precisam ser definidos pela TI do HC antes de produção.

## Proteção das operações

As rotas FastAPI verificam as permissões no backend (`Default-Private Router Pattern`); guards (`frontend/src/router/index.ts`), menus (`DefaultLayout.vue`) e botões condicionais apenas refletem as permissões retornadas por `GET /api/users/me`. Uma chamada direta sem autorização recebe HTTP `403`, e uma chamada sem token válido recebe HTTP `401`.

## Provisionamento

A interface de administração de usuários/perfis (`/configuracoes`) permanece oculta no modo mock (`somenteAdminInstitucional`). Novos usuários e alterações de perfis em ambiente institucional serão provisionados conforme política da TI do HC.
