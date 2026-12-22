## ADDED Requirements

### Requirement: Colorações especiais de lâminas carregadas do catálogo persistido
O Processamento SHALL compor o seletor de colorações de lâmina com `H&E` (`HE`) e as colorações especiais ativas do catálogo persistido, refletindo imediatamente novos cadastros. A criação avulsa de lâmina SHALL aceitar apenas `HE` ou coloração ativa (`422` caso contrário). Leitura, sugestão de lâminas e conclusão SHALL preservar compatibilidade com códigos já gravados de colorações desativadas.

#### Scenario: Nova coloração disponível imediatamente no Processamento
- **WHEN** a Coordenação cadastra uma nova coloração especial ativa (por exemplo, `ORCEINA` — `"Orceína"`)
- **THEN** a bancada do Processamento exibe `"Orceína"` ao lado de `"H&E"` e das demais colorações ativas no seletor de novas lâminas
- **AND** criar uma lâmina avulsa com `ORCEINA` é aceito e registrado com o nome correto

#### Scenario: Coloração desativada recusada em nova lâmina mas preservada em lâminas existentes
- **WHEN** uma coloração especial é desativada após ter sido usada na lâmina `A.2`
- **THEN** tentar criar nova lâmina avulsa com essa coloração responde `422`
- **AND** a bancada e o registro concluído continuam exibindo o nome da coloração da lâmina `A.2` sem erro
