import { lazy, Suspense } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import ProtectedRoute from "./components/auth/ProtectedRoute";
import { AuthProvider } from "./context/AuthContext";
import MainLayout from "./layouts/MainLayout";
import { PageSkeleton } from "./components/ui/Skeletons";
import InteractionProvider from "./components/ui/InteractionProvider";
import BaboonHome from "./pages/BaboonHome";
import Login from "./pages/Login";
import { t } from "./i18n/index.ts";
import { useLocale } from "./i18n/useLocale";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Agents = lazy(() => import("./pages/Agents"));
const Automations = lazy(() => import("./pages/Automations"));
const RobotStudio = lazy(() => import("./pages/RobotStudio"));
const Executions = lazy(() => import("./pages/Executions"));
const History = lazy(() => import("./pages/History"));
const Schedules = lazy(() => import("./pages/Schedules"));
const Logs = lazy(() => import("./pages/Logs"));
const Vault = lazy(() => import("./pages/Vault"));
const Variables = lazy(() => import("./pages/Variables"));
const Roles = lazy(() => import("./pages/Roles"));
const Users = lazy(() => import("./pages/Users"));
const Settings = lazy(() => import("./pages/Settings"));
const Templates = lazy(() => import("./pages/Templates"));
const Baboon = lazy(() => import("./pages/Baboon"));
const BaboonAssistants = lazy(() => import("./pages/BaboonAssistants"));
const McpLoginReturn = lazy(() => import("./pages/McpLoginReturn"));

// <Navigate> sozinho perde ?aba=...; este mantém a busca e o #.
function RedirectKeepingQuery({ to }: { to: string }) {
  const { search, hash } = useLocation();
  return <Navigate replace to={`${to}${search}${hash}`} />;
}
const ComponentLab = import.meta.env.DEV ? lazy(() => import("./pages/ComponentLab")) : null;

function PageLoading() {
  return <PageSkeleton />;
}

function LazyPage({ children }: { children: React.ReactNode }) {
  return <Suspense fallback={<PageLoading />}>{children}</Suspense>;
}

function NotFound() {
  return (
    <section className="not-found">
      <span className="not-found-code">404</span>
      <h2>{t("Página não encontrada")}</h2>
      <p>{t("O endereço informado não corresponde a uma área disponível do SAVANNAZ Lion.")}</p>
      <Link className="ui-button ui-button--primary ui-button--md" to="/">
        <span className="ui-button__content">{t("Voltar à visão geral")}</span>
      </Link>
    </section>
  );
}

function App() {
  // Trocar o idioma redesenha tudo a partir daqui, sem perder o que está na tela.
  useLocale();
  return (
    <InteractionProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/development/:projectId/studio" element={<ProtectedRoute><LazyPage><RobotStudio /></LazyPage></ProtectedRoute>} />
            <Route element={<ProtectedRoute><MainLayout /></ProtectedRoute>}>
              <Route path="/" element={<LazyPage><Dashboard /></LazyPage>} />
              <Route path="/devices" element={<LazyPage><Agents /></LazyPage>} />
              <Route path="/agents" element={<RedirectKeepingQuery to="/devices" />} />
              <Route path="/automations" element={<Navigate replace to="/automations/overview" />} />
              <Route path="/automations/overview" element={<LazyPage><Automations /></LazyPage>} />
              <Route path="/automations/build" element={<LazyPage><Automations /></LazyPage>} />
              <Route path="/automations/catalog" element={<Navigate replace to="/automations/catalog/robots" />} />
              <Route path="/automations/catalog/robots" element={<LazyPage><Automations /></LazyPage>} />
              <Route path="/automations/catalog/libraries" element={<LazyPage><Automations /></LazyPage>} />
              <Route path="/development" element={<Navigate replace to="/automations/build" />} />
              <Route path="/robots" element={<Navigate replace to="/automations/catalog/robots" />} />
              <Route path="/executions" element={<LazyPage><Executions /></LazyPage>} />
              <Route path="/history" element={<LazyPage><History /></LazyPage>} />
              <Route path="/schedules" element={<LazyPage><Schedules /></LazyPage>} />
              <Route path="/logs" element={<LazyPage><Logs /></LazyPage>} />
              <Route path="/variables" element={<LazyPage><Variables /></LazyPage>} />
              <Route path="/vault" element={<LazyPage><Vault /></LazyPage>} />
              <Route path="/roles" element={<LazyPage><Roles /></LazyPage>} />
              <Route path="/users" element={<LazyPage><Users /></LazyPage>} />
              <Route path="/settings" element={<LazyPage><Settings /></LazyPage>} />
              <Route path="/templates" element={<LazyPage><Templates /></LazyPage>} />
              <Route path="/baboon" element={<BaboonHome />} />
              <Route path="/baboon/mcp" element={<LazyPage><Baboon /></LazyPage>} />
              <Route path="/agentes" element={<LazyPage><BaboonAssistants /></LazyPage>} />
              <Route path="/agentes/conversas" element={<LazyPage><BaboonAssistants key="conversas" section="conversas" /></LazyPage>} />
              <Route path="/agentes/conhecimento" element={<LazyPage><BaboonAssistants key="conhecimento" section="conhecimento" /></LazyPage>} />
              <Route path="/agentes/ferramentas" element={<LazyPage><BaboonAssistants key="ferramentas" section="ferramentas" /></LazyPage>} />
              <Route path="/agentes/provedores" element={<LazyPage><BaboonAssistants key="provedores" section="provedores" /></LazyPage>} />
              <Route path="/agentes/execucoes" element={<LazyPage><BaboonAssistants key="execucoes" section="execucoes" /></LazyPage>} />
              <Route path="/agentes/auditoria" element={<LazyPage><BaboonAssistants key="auditoria" section="auditoria" /></LazyPage>} />
              <Route path="/agentes/uso" element={<LazyPage><BaboonAssistants key="uso" section="uso" /></LazyPage>} />
              <Route path="/agentes/configuracoes" element={<LazyPage><BaboonAssistants key="configuracoes" section="configuracoes" /></LazyPage>} />
              <Route path="/agentes/mcp-retorno" element={<LazyPage><McpLoginReturn /></LazyPage>} />
              {/* Endereço antigo: favoritos e links continuam abrindo a mesma aba. */}
              <Route path="/baboon/assistentes" element={<RedirectKeepingQuery to="/agentes" />} />
              {ComponentLab && <Route path="/component-lab" element={<LazyPage><ComponentLab /></LazyPage>} />}
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </InteractionProvider>
  );
}

export default App;
