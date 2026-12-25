{{/* Only the trusted fleet chart supplies grants. The generator supplies an ID. */}}
{{- define "arc.enrollment" -}}
{{- $stack := .Values.personalID -}}
{{- $seen := dict -}}
{{- $ids := dict -}}
{{- range $repo := .Values.reservedRepositories -}}
  {{- $_ := set $seen (lower $repo) true -}}
{{- end -}}
{{- range $id, $grant := .Values.enrollments -}}
  {{- if or (not (regexMatch "^u[0-9a-f]{19}$" $id)) (not $grant.products) -}}
    {{- fail "invalid stack enrollment" -}}
  {{- end -}}
  {{- $projects := dict -}}
  {{- $repos := dict -}}
  {{- $policies := dict -}}
  {{- range $campaign, $product := $grant.products -}}
    {{- $name := lower $product.full_name -}}
    {{- $number := toString $product.repository -}}
    {{- if or (hasKey $seen $name) (hasKey $ids $number) (not (regexMatch "^[1-9][0-9]*$" $number)) -}}
      {{- fail "product already reserved or invalid repository ID" -}}
    {{- end -}}
    {{- $_ := set $seen $name true -}}
    {{- $_ := set $ids $number true -}}
    {{- $_ := set $repos $campaign $name -}}
    {{- $_ := set $projects $campaign (dict "id" $number "repository" $name) -}}
    {{- $binding := dict "transport" "mounted-v1" "evaluator" $product.evaluator -}}
    {{- if $grant.automatic -}}
      {{- $_ := set $binding "automatic" true -}}
      {{- $_ := set $binding "repository" $name -}}
      {{- $_ := set $binding "id" $number -}}
      {{- $_ := set $binding "paths" (required "missing evaluator scope" $product.paths) -}}
    {{- end -}}
    {{- $_ := set $policies $campaign $binding -}}
  {{- end -}}
  {{- if eq $id $stack -}}
    {{- if $grant.automatic -}}
      {{- if ne (sha256sum (toJson $policies)) $grant.policy -}}{{ fail "stale evaluator bindings" }}{{- end -}}
      {{- $_ := set $.Values "automaticPolicy" true -}}
    {{- end -}}
    {{- $_ := set $.Values "personalDispatch" true -}}
    {{- $_ := set $.Values "repositories" $repos -}}
    {{- $_ := set $.Values "campaigns" $policies -}}
    {{- $_ := set $.Values "privatePolicyDigest" $grant.policy -}}
    {{- $_ := set $.Values "gitProjects" $projects -}}
  {{- end -}}
{{- end -}}
{{- end -}}
