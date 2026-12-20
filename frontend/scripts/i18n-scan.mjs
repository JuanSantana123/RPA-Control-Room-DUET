// Acha, pela árvore sintática, todo texto de tela escrito fora de t().
// Usado pelo contrato de idiomas (i18n-contract.mjs).
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { parseSync } from "vite";

const LETTER = /\p{L}/u;
const ACCENT = /[áàâãéêíóôõúüçÁÀÂÃÉÊÍÓÔÕÚÜÇ]/;
const TWO_WORDS = /\p{L}{2,}[^\p{L}]*\s+[^\p{L}]*\p{L}/u;
const CAPITALIZED = /^[A-ZÀ-Ú][a-zà-ú]{2,}(?:[.:…?!]+)?$/u;
// Marcas, siglas e nomes técnicos não mudam de idioma.
const NEVER = /^(?:SAVANNAZ|Savannaz|Lion|Cheetah|Baboon|Python|Windows|Excel|Microsoft|Google|Gmail|OpenAI|Anthropic|Bearer|Escape|Enter|Home|End|Tab|Backspace|Delete|Shift|Control|Space|Content|Authorization|Promise|Object|Error|File|Blob|Ctrl K|Cron|Markdown)$/;
// Atributos e propriedades que o navegador ou o código lê, não a pessoa.
const CODE_NAMES = /^(?:class|className|\w+Class(?:Name)?|style|d|viewBox|transform|points|id|key|type|role|href|to|path|src|htmlFor|autoComplete|rel|target|method|variant|tone|size|as|sizes|accept|pattern|font\w*|lineHeight|language|theme|headers|Accept|media|gridTemplate\w*|boxShadow|background\w*|color|border\w*|transition|animation|sandbox|allow|slug|icon|locale|timeZone|wordWrap|\w*Selector)$|^data-(?!label$)|^aria-(?:live|controls|current|haspopup|labelledby|describedby|autocomplete|sort|orientation|pressed|expanded)$/;
const CODE_CALLS = /^(?:t|msg|console\.\w+|.*\.(?:includes|startsWith|endsWith|indexOf|split|querySelector(?:All)?|closest|matches|matchMedia|addEventListener|removeEventListener|getItem|setItem|removeItem|setProperty|getPropertyValue|getAttribute|setAttribute|createElement|get|append|localeCompare|replace|replaceAll|test|match|execCommand|defineTheme|setTheme|has|getElementById)|RegExp|URL|Set|Map|import|require|matchMedia|Intl\.\w+|clsx|cx|classNames)$/;

const nameOf = (node) => {
  if (!node) return "";
  if (node.type === "Identifier" || node.type === "JSXIdentifier") return node.name;
  if (node.type === "JSXNamespacedName") return `${node.namespace.name}:${node.name.name}`;
  if (node.type === "Literal") return String(node.value);
  if (node.type === "MemberExpression") return `${nameOf(node.object) || "_"}.${nameOf(node.property)}`;
  if (node.type === "ThisExpression") return "this";
  return "";
};

export function looksLikeText(value) {
  const text = value.trim();
  if (!LETTER.test(text) || NEVER.test(text)) return false;
  // Medida de CSS.
  if (/^(?:min\(|max\(|\d+(?:px)? )[\d\sa-z(),+-]*$/.test(text) && /\dpx/.test(text)) return false;
  // Consulta de mídia e aviso para quem programa.
  if (/^\([\w-]+:|must be used within|deve ser utilizado dentro de/.test(text)) return false;
  if (ACCENT.test(text)) return true;
  if (/^[\w.-]*[\\/@#_<>{}[\]=][^\s]*$/.test(text)) return false;
  return TWO_WORDS.test(text) || CAPITALIZED.test(text);
}

/** Verdadeiro se a posição é lida pelo código, e não mostrada. */
function codePosition(node, parents) {
  // Dentro de onClick/onChange, palavra solta é valor, não texto da tela.
  if (node.type === "Literal" && /^[a-zà-ú]+$/.test(node.value) && parents.some((item) => item.type === "JSXAttribute" && /^on[A-Z]/.test(nameOf(item.name) ?? ""))) return true;
  if (parents.some((item) => item.type === "JSXAttribute" && /^(?:className|style|inputMode|type|role|id|htmlFor|name|autoComplete|key)$/.test(nameOf(item.name)))) return true;
  // value="root" é código; value="Sem pasta" é texto.
  if (/^[a-z_]+$/.test(String(node.value)) && parents.some((item) => item.type === "JSXAttribute" && nameOf(item.name) === "value")) return true;
  for (let i = parents.length - 1, child = node; i >= 0; child = parents[i], i -= 1) {
    const parent = parents[i];
    switch (parent.type) {
      case "ImportDeclaration": case "ImportExpression": case "ExportNamedDeclaration": case "ExportAllDeclaration":
        return child === parent.source;
      case "TSLiteralType": case "TSEnumMember": case "ExpressionStatement": case "SwitchCase":
        if (parent.type === "SwitchCase") { if (child === parent.test) return true; break; }
        if (parent.type === "ExpressionStatement") { if (child.type === "Literal") return true; return false; }
        return true;
      case "BinaryExpression":
        if (parent.operator !== "+" && parent.operator !== "??") return true;
        break;
      case "MemberExpression": if (child === parent.property) return true; break;
      case "Property": case "PropertyDefinition":
        if (child === parent.key) return true;
        if (CODE_NAMES.test(nameOf(parent.key))) return true;
        break;
      case "JSXAttribute": return CODE_NAMES.test(nameOf(parent.name));
      case "JSXExpressionContainer": if (parents[i - 1]?.type !== "JSXAttribute") return false; break;
      case "CallExpression": case "NewExpression":
        if (child === parent.callee) break;
        return CODE_CALLS.test(nameOf(parent.callee));
      case "TaggedTemplateExpression": return true;
      case "ConditionalExpression": if (child === parent.test) return true; break;
      case "VariableDeclarator": return CODE_NAMES.test(nameOf(parent.id)) || /^[A-Z_]*(?:KEY|URL|PATH|CLASS|EVENT|SELECTOR)$/.test(nameOf(parent.id));
      case "ArrowFunctionExpression": case "FunctionDeclaration": case "FunctionExpression": case "BlockStatement": case "Program":
        return false;
      default: break;
    }
  }
  return false;
}

/** Percorre a árvore em profundidade, com a pilha de pais. */
export function walk(node, visit, parents = []) {
  if (!node || typeof node.type !== "string") return;
  if (visit(node, parents) === false) return;
  parents.push(node);
  for (const key of Object.keys(node)) {
    if (key === "type" || key === "start" || key === "end") continue;
    const value = node[key];
    if (Array.isArray(value)) value.forEach((item) => walk(item, visit, parents));
    else if (value && typeof value === "object") walk(value, visit, parents);
  }
  parents.pop();
}

export const insideFunction = (parents) => parents.some((item) => /Function/.test(item.type));

export function parse(file, source = readFileSync(file, "utf8")) {
  const result = parseSync(file, source);
  if (result.errors.length) throw new Error(`${file}: ${result.errors[0].message}`);
  return { source, program: result.program };
}

/** Textos de tela fora de t(): { node, parents, kind, text }. */
export function findTexts(program) {
  const found = [];
  walk(program, (node, parents) => {
    const parent = parents[parents.length - 1];
    if (node.type.startsWith("TS") && !/^TS(?:AsExpression|SatisfiesExpression|NonNullExpression)$/.test(node.type)) return false;
    if (node.type === "CallExpression" && /^(?:t|msg)$/.test(nameOf(node.callee))) {
      // Os parâmetros ainda podem esconder texto: t("{n} itens", { n: cond ? "Um" : "..." }).
      const [first, ...rest] = node.arguments;
      if (first && first.type !== "Literal") walk(first, (inner) => { if (inner.type === "TemplateLiteral") found.push({ node: inner, parents: [...parents, node], kind: "dynamic", text: "t(`…`)" }); });
      parents.push(node); rest.forEach((item) => walk(item, (inner, up) => check(inner, up), [...parents])); parents.pop();
      return false;
    }
    return check(node, parents, parent);
  });
  return found;

  function check(node, parents, parent = parents[parents.length - 1]) {
    if (node.type === "JSXText") {
      const text = node.value.replace(/\s+/g, " ").trim();
      if (LETTER.test(text) && !NEVER.test(text)) found.push({ node, parents: [...parents], kind: "jsx", text });
    } else if (node.type === "Literal" && typeof node.value === "string") {
      if (looksLikeText(node.value) && !codePosition(node, parents)) found.push({ node, parents: [...parents], kind: "literal", text: node.value });
      // Título em maiúsculas: eyebrow="INFRAESTRUTURA".
      else if (parent?.type === "JSXAttribute" && /^[A-ZÀ-Ú]{4,}$/.test(node.value) && nameOf(parent.name) !== "value" && !NEVER.test(node.value) && !codePosition(node, parents)) found.push({ node, parents: [...parents], kind: "literal", text: node.value });
      // "item"/"itens": palavra solta escolhida por uma condição dentro da tela.
      else if (parent?.type === "ConditionalExpression" && node !== parent.test && /^\s?[a-zà-ú]{1,}$/.test(node.value) && !codePosition(node, parents)
        && parents.some((item) => item.type === "TemplateLiteral" || (item.type === "JSXExpressionContainer" && parents[parents.indexOf(item) - 1]?.type !== "JSXAttribute"))) {
        found.push({ node, parents: [...parents], kind: "piece", text: node.value });
      }
      // n === 1 ? "falha" : "falhas", mesmo longe da tela.
      else if (parent?.type === "ConditionalExpression" && node !== parent.test && /^[a-zà-ú]{3,}$/.test(node.value) && [parent.consequent, parent.alternate].every((item) => item.type === "Literal" && typeof item.value === "string")
        && parent.consequent.value !== parent.alternate.value && /s$/.test(parent.alternate.value) && parent.consequent.value.slice(0, 3) === parent.alternate.value.slice(0, 3)) {
        found.push({ node, parents: [...parents], kind: "piece", text: node.value });
      }
    } else if (node.type === "TemplateLiteral") {
      const text = node.quasis.map((quasi, index) => quasi.value.cooked + (index < node.expressions.length ? `{${index}}` : "")).join("");
      const words = node.quasis.map((quasi) => quasi.value.cooked).join(" ");
      const solid = words.trim();
      // Caminho da API ou nome de arquivo.
      if (/^(?:\{0\})?\/[^\s]*$/.test(text) || /^\S+\.(?:exe|zip|csv)$/.test(text)) return undefined;
      if (solid && (looksLikeText(solid) || /(?:^|\s)\p{L}{3,}(?:\s|$)/u.test(solid)) && !/^[\w./:?&=%-]*$/.test(solid.replace(/\s/g, "")) === false && !codePosition(node, parents)) found.push({ node, parents: [...parents], kind: "template", text });
      // `${n} falhas`, `${a} de ${b}`: palavra comum solta entre valores.
      else if (/(?:^|\s)(?!(?:ms|min)(?:\s|$))(?:[aeo]|[a-zà-ú]{2,})(?:\s|$)/.test(words) && !/[/<>=]|--|px|var\(|\w:\s*$/.test(words) && !codePosition(node, parents)) found.push({ node, parents: [...parents], kind: "template", text });
      // `Credenciais — ${nome}`: palavra com inicial maiúscula junto de um valor.
      else if ((looksLikeText(solid) || /(?:^|[\s(“"—])\p{Lu}\p{Ll}{3,}(?:[\s:,.)”"—]|$)/u.test(words)) && !codePosition(node, parents)) found.push({ node, parents: [...parents], kind: "template", text });
    }
    return undefined;
  }
}

export function sourceFiles(root) {
  return readdirSync(root, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile() && /\.tsx?$/.test(entry.name) && !entry.name.endsWith(".d.ts"))
    .map((entry) => path.join(entry.parentPath, entry.name).replaceAll("\\", "/"))
    .filter((file) => !file.includes("/i18n/"))
    .sort();
}
