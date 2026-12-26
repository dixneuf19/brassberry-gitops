.PHONY: template
template:
	kubectl kustomize manifests/

.PHONY: deploy
deploy:
	kubectl apply --server-side -k manifests/
