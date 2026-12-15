// Compara dois arquivos e falha se forem diferentes; remove o segundo (temporário).
import { readFileSync, rmSync } from "node:fs";

const [expected, generated] = process.argv.slice(2);
const same = readFileSync(expected, "utf8") === readFileSync(generated, "utf8");
rmSync(generated);
if (!same) {
  console.error(`${expected} desatualizado: rode npm run gen:api`);
  process.exit(1);
}
console.log("cliente da API em dia");
