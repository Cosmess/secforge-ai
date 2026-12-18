import { useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import { JudgeSettingsCard } from "../components/Judge";
import { PageTitle } from "../components/Layout";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";

// Configurações da instalação, só leitura (ADR-0030): a interface não amplia o que o `serve`
// permite. Quem tem o token não habilita produção nem desliga o sandbox por aqui.
export function SettingsPage() {
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => call(api.GET("/v1/settings")) });

  return (
    <>
      <PageTitle kicker="Instalação" title="Configurações" />
      <ErrorText error={settings.error} />
      <Card>
        <CardHeader
          title="Como esta instalação foi iniciada"
          description="Para mudar, reinicie o servidor com a opção ou a variável de ambiente indicada. Nada aqui é alterável pela interface."
        />
        <table className="w-full text-left text-sm" data-testid="settings">
          <thead className="text-xs text-zinc-500">
            <tr>
              <th className="py-1 pr-3 font-medium">Configuração</th>
              <th className="py-1 pr-3 font-medium">Valor</th>
              <th className="py-1 font-medium">Como mudar</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800">
            {settings.data?.map((s) => (
              <tr key={s.key}>
                <td className="py-2 pr-3 align-top">
                  <span className="text-zinc-200">{s.label}</span>
                  <span className="block text-xs text-zinc-500">{s.description}</span>
                </td>
                <td className="py-2 pr-3 align-top font-mono text-xs text-zinc-200">{s.value}</td>
                <td className="py-2 align-top font-mono text-xs text-zinc-400">
                  {s.flag}
                  <span className="block text-zinc-500">{s.env}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <JudgeSettingsCard />
    </>
  );
}
