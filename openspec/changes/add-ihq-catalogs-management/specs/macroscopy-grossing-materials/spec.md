## ADDED Requirements

### Requirement: Colorações especiais carregadas do catálogo persistido
A Macroscopia SHALL carregar colorações especiais ativas a partir do catálogo persistido, refletindo imediatamente novos cadastros. Novas marcações em cassetes SHALL validar o código contra colorações ativas em `ap_coloracoes_especiais`, recusando códigos inexistentes, desativados ou `HE` com `422`. Cassetes com coloração posteriormente desativada SHALL permanecer legíveis e editáveis nos demais campos.

#### Scenario: Nova coloração disponível imediatamente na Macroscopia
- **WHEN** a Coordenação cadastra uma nova coloração especial ativa (por exemplo, `ORCEINA` — `"Orceína"`)
- **THEN** a bancada de Macroscopia passa a exibi-la no seletor de colorações especiais dos cassetes
- **AND** marcar essa coloração em um cassete é aceito e persistido pelo backend

#### Scenario: Coloração desativada recusada em nova marcação mas preservada em cassete existente
- **WHEN** uma coloração especial é desativada após ter sido marcada no cassete `A`
- **THEN** tentar marcá-la em um novo cassete `B` responde `422`
- **AND** o cassete `A` continua exibindo o nome da coloração e permite alterar descrição ou fragmentos preservando a marcação existente
