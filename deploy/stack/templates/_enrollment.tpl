{{- define "arc.enrollment" -}}
{{- if and .Values.enabled .Values.personalID -}}
  {{- if or (not (regexMatch "^u[0-9a-f]{19}$" .Values.personalID)) (not .Values.automated) (not .Values.deviceLogin) (not .Values.gitCA) (not .Values.workspaceTransferImage) -}}
    {{- fail "a routed stack requires device login, Git trust and workspace transfer" -}}
  {{- end -}}
  {{- if not (regexMatch (printf "^%s/arc/evaluator@sha256:[a-f0-9]{64}$" (regexQuoteMeta .Values.registry)) (default "" .Values.checksImage)) -}}
    {{- fail "pin checksImage for every stack" -}}
  {{- end -}}
  {{- if or .Values.workspaceProbeImage .Values.qualificationImage .Values.repositories .Values.gitProjects .Values.enrollments .Values.privatePolicyDigest -}}
    {{- fail "import repository grants into the campaign database before deployment" -}}
  {{- end -}}
{{- end -}}
{{- end -}}
