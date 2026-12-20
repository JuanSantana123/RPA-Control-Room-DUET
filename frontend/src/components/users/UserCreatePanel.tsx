// ============================================================
// SAVANNAZ CORE - USERS - CREATE PANEL
// ============================================================
//
// Formulário visual de criação de usuários.
//
// Responsabilidade:
// - receber username;
// - receber nome completo;
// - avisar como a senha inicial será entregue;
// - permitir seleção da Role inicial;
// - encaminhar a solicitação de criação.
//
// A decisão de exibir este componente continua pertencendo
// à página, baseada na permissão Users:create.
//
// Este componente NÃO:
// - cria usuários diretamente;
// - executa chamadas HTTP;
// - valida permissões;
// - carrega Roles.
// ============================================================

import type {
    SecondFactor,
    UserAvailableRole,
} from "../../types/users";
import PremiumSelect from "../ui/PremiumSelect";
import { KeyRound, UserRound } from "lucide-react";
import { Button } from "../ui/Button";
import { TextField } from "../ui/TextField";
import { SignInFields } from "./SignInFields";
import { t } from "../../i18n/index.ts";


// ============================================================
// PROPS
// ============================================================

interface UserCreatePanelProps {
    username: string;

    setUsername:
        (value: string) => void;

    name: string;

    setName:
        (value: string) => void;

    email: string;
    setEmail: (value: string) => void;
    secondFactor: SecondFactor;
    setSecondFactor: (value: SecondFactor) => void;
    emailReady: boolean | null;

    roles:
        UserAvailableRole[];

    selectedRoleId:
        number | "";

    setSelectedRoleId:
        (value: number | "") => void;

    creating: boolean;
    onCreate:
        () => void | Promise<void>;
}


// ============================================================
// COMPONENTE
// ============================================================

function UserCreatePanel({
    username,
    setUsername,
    name,
    setName,
    email,
    setEmail,
    secondFactor,
    setSecondFactor,
    emailReady,
    roles,
    selectedRoleId,
    setSelectedRoleId,
    creating,
    onCreate,
}: UserCreatePanelProps) {

    const deliveryNote = email.trim() && emailReady
        ? t("O SAVANNAZ cria a senha inicial e envia para o e-mail informado. Ela vale por 15 minutos e a pessoa cria a própria no primeiro acesso.")
        : email.trim() && emailReady === false
            ? t("O envio de e-mail não está configurado: a senha inicial aparece na tela uma única vez, para você entregar. Ela vale por 15 minutos.")
            : email.trim()
                ? t("O SAVANNAZ cria a senha inicial e envia por e-mail, se o envio estiver configurado. Ela vale por 15 minutos.")
                : t("Sem e-mail, a senha inicial aparece na tela uma única vez, para você entregar. Ela vale por 15 minutos.");

    return (
        <section className="users-panel">

            {/* ==================================================
                CABEÇALHO
                ================================================== */}

            <div className="users-panel-header ui-panel-header">

                <div className="users-panel-heading ui-panel-header__identity">

                    <div className="users-panel-icon ui-panel-header__icon">
                        <UserRound size={18} strokeWidth={1.8} aria-hidden="true" />
                    </div>

                    <div className="ui-panel-header__copy">

                        <h2>
                            {t("Novo usuário")}
                        </h2>

                        <p>
                            {t("Cadastre um novo acesso ao Control Room")}
                        </p>

                    </div>

                </div>

            </div>


            {/* ==================================================
                FORMULÁRIO
                ================================================== */}

            <div className="users-form-content">

                <div className="users-form-grid">

                    <TextField
                            id="new-user-username"
                            label={t("Nome de usuário")}
                            type="text"
                            autoComplete="username"
                            placeholder={t("Digite o nome de usuário")}
                            value={username}
                            onChange={(event) =>
                                setUsername(
                                    event.target.value
                                )
                            }
                    />


                    <TextField
                            id="new-user-name"
                            label={t("Nome completo")}
                            type="text"
                            autoComplete="name"
                            placeholder={t("Digite o nome")}
                            value={name}
                            onChange={(event) =>
                                setName(
                                    event.target.value
                                )
                            }
                    />


                    <div className="users-field-group">

                        <label htmlFor="new-user-role">
                            {t("Perfil inicial")}
                        </label>

                        <PremiumSelect
                            id="new-user-role"
                            value={selectedRoleId}
                            onChange={(event) => {

                                const value =
                                    event.target.value;

                                setSelectedRoleId(
                                    value
                                        ? Number(value)
                                        : ""
                                );
                            }}
                        >

                            <option value="">
                                {t("Sem perfil")}
                            </option>

                            {roles.map(
                                (role) => (

                                    <option
                                        key={role.id}
                                        value={role.id}
                                    >
                                        {role.name}
                                    </option>

                                )
                            )}

                        </PremiumSelect>

                    </div>

                    <SignInFields
                        idPrefix="new-user"
                        email={email}
                        onEmailChange={setEmail}
                        secondFactor={secondFactor}
                        onSecondFactorChange={setSecondFactor}
                        emailReady={emailReady}
                    />

                </div>

                <p className="users-form-note" role="status">
                    <KeyRound size={16} strokeWidth={1.8} aria-hidden="true" />
                    <span>{deliveryNote}</span>
                </p>


                <div className="users-form-actions">

                    <Button
                        variant="primary"
                        disabled={creating}
                        onClick={onCreate}
                    >
                        {creating ? t("Criando...") : t("Criar usuário")}
                    </Button>

                </div>

            </div>

        </section>
    );
}


// ============================================================
// EXPORTAÇÃO
// ============================================================

export default UserCreatePanel;
