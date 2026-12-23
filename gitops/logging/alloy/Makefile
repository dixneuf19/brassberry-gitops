HELM_RELEASE=alloy
NAMESPACE=logging
HELM_ARGS=-f values.yaml --set-file alloy.alloy.configMap.content=config.alloy

dependency:
	helm dependency update

template:
	helm template -n "${NAMESPACE}" "${HELM_RELEASE}" . ${HELM_ARGS}

# Runs the Alloy version that the chart deploys
validate:
	image="$$(helm template -n "${NAMESPACE}" "${HELM_RELEASE}" . ${HELM_ARGS} | awk '$$1 == "image:" {print $$2; exit}')" && \
	docker run --rm -v "${CURDIR}/config.alloy:/config.alloy:ro" "$$image" validate /config.alloy

deploy:
	helm upgrade --install -n "${NAMESPACE}" --create-namespace "${HELM_RELEASE}" . ${HELM_ARGS}

status:
	helm status -n "${NAMESPACE}" "${HELM_RELEASE}"

uninstall:
	helm uninstall -n "${NAMESPACE}" "${HELM_RELEASE}"
