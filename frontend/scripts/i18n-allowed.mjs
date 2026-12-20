// Textos que não mudam de idioma de propósito.
// "*" na chave vale para todos os arquivos; ["*"] no valor libera o arquivo.
export const ALLOWED = {
  // Nome técnico do pacote Python.
  "*": ["import_name"],
  // Marca e nomes de produto.
  "src/brand/registry.ts": ["*"],
  // Nome do arquivo baixado.
  "src/components/logs/logExport.ts": ["savannaz-logs-{0}.csv"],
  // Campo do molde do provedor: o Lion troca {chave} na hora do pedido.
  "src/components/baboon/assistants/AssistantProvidersPanel.tsx": ["Bearer {chave}"],
  "src/components/baboon/assistants/AssistantVectorStoresPanel.tsx": ["Bearer {chave}"],
  // Palavras que o servidor confere; a tela mostra e aceita a do idioma da pessoa.
  "src/components/baboon/assistants/AssistantSettingsPanel.tsx": ["ALTERAR LIMITES", "página"],
  "src/components/baboon/assistants/assistantEditorRules.ts": ["PODE AGIR"],
  "src/components/baboon/assistants/templateJson.ts": ["CHAVE NO ENDEREÇO"],
  // Catálogo de componentes, só existe em desenvolvimento.
  "src/pages/ComponentLab.tsx": ["*"],
};
