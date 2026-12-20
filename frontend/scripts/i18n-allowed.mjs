// Textos que não mudam de idioma de propósito.
// "*" na chave vale para todos os arquivos; ["*"] no valor libera o arquivo.
export const ALLOWED = {
  // Nome técnico do pacote Python.
  "*": ["import_name"],
  // Marca e nomes de produto.
  "src/brand/registry.ts": ["*"],
  // Nome do arquivo baixado.
  "src/components/logs/logExport.ts": ["savannaz-logs-{0}.csv"],
  // Catálogo de componentes, só existe em desenvolvimento.
  "src/pages/ComponentLab.tsx": ["*"],
};
