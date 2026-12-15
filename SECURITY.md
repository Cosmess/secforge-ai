# Política de segurança

## Reportando uma vulnerabilidade

**Não abra issue pública** para vulnerabilidades. Use o relato privado do GitHub: aba **Security** do repositório, **Report a vulnerability**. Inclua versão ou commit, passos de reprodução em ambiente de laboratório, impacto esperado e, se possível, uma sugestão de correção.

O projeto é mantido por uma pessoa, então os prazos são de melhor esforço: a intenção é confirmar o recebimento em poucos dias e combinar a divulgação coordenada depois da correção. Não há programa de recompensas.

## Versões suportadas

Ainda não há releases. Enquanto o projeto estiver na fase inicial, apenas o branch `main` recebe correções.

## O que é relevante

- Escape de escopo: a ferramenta alcançar destinos fora da autorização (SSRF, redirects, DNS rebinding, subrequests do browser).
- Falhas de isolamento do browser ou do container.
- Vazamento de segredos, cookies, evidências ou PII em logs, relatórios, banco ou envios externos.
- XSS ou HTML ativo na UI e nos relatórios.
- Execução de código a partir de catálogos, probes ou perfis.
- Injeção que altere política, escopo ou resultado.
- Falhas na cadeia de suprimentos do próprio repositório (workflows, dependências, imagens).

O [modelo de ameaças](docs/threat-model.md) lista os controles pretendidos e os riscos residuais conhecidos.

## Uso autorizado

SecForge AI existe para **avaliações autorizadas**. Use apenas em sistemas que você possui ou para os quais tem autorização por escrito, respeitando as regras de cada programa de bug bounty. Relatos que envolvam teste contra terceiros sem autorização não serão tratados como pesquisa de boa-fé. Ao testar a própria ferramenta, use somente o laboratório local e dados sintéticos.
