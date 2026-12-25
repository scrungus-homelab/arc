{{- define "arc.enrollment" -}}
{{- if and .Values.enabled .Values.routed -}}
  {{- if or (not .Values.gitCA) (not .Values.workspaceTransferImage) -}}
    {{- fail "a routed stack requires Git trust and workspace transfer" -}}
  {{- end -}}
  {{- if not .Values.personalID -}}
    {{- if or (ne .Release.Namespace "arc-controller") (not .Values.gitProjects) -}}
      {{- fail "expected owner GitHub App projects" -}}
    {{- end -}}
    {{- range $name, $project := .Values.gitProjects -}}
      {{- if or (not (hasKey $.Values.repositories $name)) (not $project.repository) (ne (index $.Values.repositories $name) $project.repository) (not (regexMatch "^[1-9][0-9]{0,18}$" (default "" $project.id))) -}}
        {{- fail "owner GitHub App project must match a registered repository and ID" -}}
      {{- end -}}
    {{- end -}}
  {{- else if or (not (regexMatch "^u[0-9a-f]{19}$" .Values.personalID)) (not .Values.automated) (not .Values.deviceLogin) -}}
    {{- fail "a routed stack requires device login, Git trust and workspace transfer" -}}
  {{- end -}}
  {{- if not (regexMatch (printf "^%s/arc/evaluator@sha256:[a-f0-9]{64}$" (regexQuoteMeta .Values.registry)) (default "" .Values.checksImage)) -}}
    {{- fail "pin checksImage for every stack" -}}
  {{- end -}}
  {{- if and .Values.personalID (or .Values.workspaceProbeImage .Values.qualificationImage .Values.repositories .Values.gitProjects .Values.enrollments .Values.privatePolicyDigest) -}}
    {{- fail "import repository grants into the campaign database before deployment" -}}
  {{- end -}}
{{- end -}}
{{- end -}}
