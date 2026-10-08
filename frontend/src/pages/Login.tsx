import { Activity, Boxes, LockKeyhole, PackageCheck, ShieldCheck, UserRound } from "lucide-react";
import { BrandMark } from "../components/brand/BrandMark";
import { ThemeSwitcher } from "../components/theme/ThemeSwitcher";
import { useLogin } from "../hooks/auth/useLogin";
import { Button } from "../components/ui/Button";
import { TextField } from "../components/ui/TextField";
import "../styles/login.css";

export default function Login() {
  const { username, setUsername, password, setPassword, errorMessage, isSubmitting, handleLogin } = useLogin();
  return (
    <main className="login-page">
      <div className="login-topbar"><ThemeSwitcher /></div>
      <section className="login-intro" aria-labelledby="login-product-title">
        <div className="login-brand-row">
          <BrandMark />
          <span className="login-environment"><ShieldCheck size={14} /> Control Room privado</span>
        </div>
        <div className="login-circuit" aria-hidden="true">
          <svg viewBox="0 0 760 340" preserveAspectRatio="xMidYMid meet">
            <path className="login-circuit__grid" d="M52 58H708M52 170H708M52 282H708M164 28V312M380 28V312M596 28V312" />
            <path className="login-circuit__route login-circuit__route--primary" d="M54 90C156 90 151 170 264 170H494C607 170 600 250 706 250" />
            <path className="login-circuit__route login-circuit__route--signal" d="M54 250C158 250 151 170 264 170H494C606 170 600 90 706 90" />
            <circle className="login-circuit__node" cx="54" cy="90" r="7" />
            <circle className="login-circuit__node" cx="54" cy="250" r="7" />
            <circle className="login-circuit__junction" cx="380" cy="170" r="13" />
            <circle className="login-circuit__pulse" cx="380" cy="170" r="26" />
            <circle className="login-circuit__node login-circuit__node--active" cx="706" cy="90" r="7" />
            <circle className="login-circuit__node login-circuit__node--active" cx="706" cy="250" r="7" />
          </svg>
        </div>
        <div className="login-intro-copy">
          <span className="login-kicker">SAVANNAZ Lion</span>
          <h1 id="login-product-title">Da ideia à execução, sem perder o controle.</h1>
          <p>Construa, publique e acompanhe automações em uma operação privada, rastreável e pronta para crescer.</p>
        </div>
        <ol className="login-journey" aria-label="Jornada de automação">
          <li><Boxes size={16} /><span>Construir</span></li>
          <li><PackageCheck size={16} /><span>Publicar</span></li>
          <li><Activity size={16} /><span>Operar</span></li>
        </ol>
      </section>
      <section className="login-panel" aria-labelledby="login-title">
        <div className="login-card">
          <div className="login-card-heading">
            <span className="login-eyebrow"><LockKeyhole size={14} /> Acesso protegido</span>
            <h2 className="login-title" id="login-title">Entre no SAVANNAZ Lion</h2>
            <p className="login-description">Acesse seu ambiente de automação.</p>
          </div>
          <form onSubmit={handleLogin} noValidate>
            <TextField
              id="username"
              label="Usuário"
              type="text"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Seu usuário"
              autoComplete="username"
              leadingIcon={<UserRound size={18} />}
              containerClassName="login-field"
              required
              autoFocus
            />
            <TextField
              id="password"
              label="Senha"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Sua senha"
              autoComplete="current-password"
              leadingIcon={<LockKeyhole size={18} />}
              containerClassName="login-field login-field-password"
              required
            />
            {errorMessage && <div className="login-error" role="alert" aria-live="assertive">{errorMessage}</div>}
            <Button
              type="submit"
              variant="primary"
              size="lg"
              fullWidth
              className="login-submit"
              busy={isSubmitting}
              loadingLabel="Autenticando"
              disabled={!username || !password}
            >
              Entrar no SAVANNAZ
            </Button>
          </form>
          <p className="login-help">Problemas para entrar? Confirme o endereço da instalação ou procure o administrador.</p>
        </div>
      </section>
    </main>
  );
}
