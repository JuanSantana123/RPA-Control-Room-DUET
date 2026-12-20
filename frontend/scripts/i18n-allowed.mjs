// Textos que não mudam de idioma de propósito.
// "*" na chave vale para todos os arquivos; ["*"] no valor libera o arquivo.
export const ALLOWED = {
  "*": [],
  // Marca e nomes de produto.
  "src/brand/registry.ts": ["*"],
  // Catálogo de componentes, só existe em desenvolvimento.
  "src/pages/ComponentLab.tsx": ["*"],
};
