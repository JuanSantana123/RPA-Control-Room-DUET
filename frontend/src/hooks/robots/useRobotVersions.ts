import { useCallback, useRef, useState } from "react";

import api from "../../services/api";
import {
    downloadRobotVersion,
    listRobotVersions,
} from "../../services/robotPackagesApi";
import type {
    Robot,
    RobotLibraryDependency,
    RobotReleaseVersion,
} from "../../types/robots";
import { downloadBlob } from "../../utils/browserDownload";
import { obterMensagemErro } from "../../utils/robotErrors";
import { t } from "../../i18n/index.ts";


export function useRobotVersions() {
    const [selectedRobot, setSelectedRobot] = useState<Robot | null>(null);
    const [versions, setVersions] = useState<RobotReleaseVersion[]>([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [downloadingVersion, setDownloadingVersion] = useState<number | null>(null);
    const [expandedVersion, setExpandedVersion] = useState<number | null>(null);
    const [loadingLibraries, setLoadingLibraries] = useState<number | null>(null);
    const [librariesByVersion, setLibrariesByVersion] = useState<Record<number, RobotLibraryDependency[]>>({});
    const requestSequence = useRef(0);

    const loadVersions = useCallback(async (robot: Robot) => {
        const sequence = ++requestSequence.current;
        setSelectedRobot(robot);
        setVersions([]);
        setExpandedVersion(null);
        setLibrariesByVersion({});
        setError("");
        setLoading(true);

        try {
            const robotVersions = await listRobotVersions(robot.id);
            if (sequence !== requestSequence.current) return;
            setVersions(robotVersions);
        } catch (requestError) {
            if (sequence !== requestSequence.current) return;
            setError(obterMensagemErro(
                requestError,
                t("Não foi possível carregar o histórico de versões de \"{name}\".", { name: robot.name }),
            ));
        } finally {
            if (sequence === requestSequence.current) setLoading(false);
        }
    }, []);

    const close = useCallback(() => {
        requestSequence.current += 1;
        setSelectedRobot(null);
        setVersions([]);
        setError("");
        setLoading(false);
        setDownloadingVersion(null);
        setExpandedVersion(null);
        setLoadingLibraries(null);
        setLibrariesByVersion({});
    }, []);

    const downloadVersion = useCallback(async (version: RobotReleaseVersion) => {
        if (!selectedRobot || downloadingVersion !== null) return;
        setDownloadingVersion(version.version);
        setError("");

        try {
            const blob = await downloadRobotVersion(
                selectedRobot.id,
                version.version,
            );

            downloadBlob(
                blob,
                version.filename,
            );
        } catch (requestError) {
            setError(obterMensagemErro(
                requestError,
                t("A versão v{version} não pôde ser baixada. O servidor verificou o artefato e pode ter encontrado uma inconsistência.", { version: version.version }),
            ));
        } finally {
            setDownloadingVersion(null);
        }
    }, [downloadingVersion, selectedRobot]);

    const toggleLibraries = useCallback(async (version: RobotReleaseVersion) => {
        if (!selectedRobot) return;
        if (expandedVersion === version.version) {
            setExpandedVersion(null);
            return;
        }

        setExpandedVersion(version.version);
        if (librariesByVersion[version.version]) return;

        setLoadingLibraries(version.version);
        setError("");
        try {
            const response = await api.get(
                `/robots/${selectedRobot.id}/versions/${version.version}/libraries`,
            );
            setLibrariesByVersion((current) => ({
                ...current,
                [version.version]: response.data?.libraries ?? [],
            }));
        } catch (requestError) {
            setExpandedVersion(null);
            setError(obterMensagemErro(
                requestError,
                t("Não foi possível consultar as bibliotecas da versão v{version}.", { version: version.version }),
            ));
        } finally {
            setLoadingLibraries(null);
        }
    }, [expandedVersion, librariesByVersion, selectedRobot]);

    return {
        selectedRobot,
        versions,
        loading,
        error,
        downloadingVersion,
        expandedVersion,
        loadingLibraries,
        librariesByVersion,
        open: loadVersions,
        retry: selectedRobot ? () => loadVersions(selectedRobot) : undefined,
        close,
        downloadVersion,
        toggleLibraries,
    };
}
