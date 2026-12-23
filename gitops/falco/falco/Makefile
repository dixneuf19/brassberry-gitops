HELM_RELEASE=falco
NAMESPACE=falco

dependency:
	helm dependency update

template:
	helm template -n "${NAMESPACE}" "${HELM_RELEASE}" . -f values.yaml

deploy:
	helm upgrade --install --create-namespace -n "${NAMESPACE}" "${HELM_RELEASE}" . -f values.yaml

status:
	helm status -n "${NAMESPACE}" "${HELM_RELEASE}"

uninstall:
	helm uninstall -n "${NAMESPACE}" "${HELM_RELEASE}"

.PHONY: dependency template deploy status uninstall
