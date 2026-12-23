HELM_RELEASE=alloy
NAMESPACE=logging

dependency:
	helm dependency update

template:
	helm template -n "${NAMESPACE}" "${HELM_RELEASE}" . -f values.yaml

# Runs the Alloy version that the chart deploys
validate:
	image="$$(helm template -n "${NAMESPACE}" "${HELM_RELEASE}" . -f values.yaml | awk '$$1 == "image:" {print $$2; exit}')" && \
	docker run --rm -v "${CURDIR}/templates/_config.alloy:/config.alloy:ro" "$$image" validate /config.alloy

deploy:
	helm upgrade --install -n "${NAMESPACE}" --create-namespace "${HELM_RELEASE}" . -f values.yaml

status:
	helm status -n "${NAMESPACE}" "${HELM_RELEASE}"

uninstall:
	helm uninstall -n "${NAMESPACE}" "${HELM_RELEASE}"
