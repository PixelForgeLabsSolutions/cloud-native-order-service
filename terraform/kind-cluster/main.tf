# =============================================================================
# Terraform config for spinning up a local KinD (Kubernetes in Docker) cluster
# =============================================================================

terraform {
  required_version = ">= 1.5.0"
  required_providers {
    kind = {
      source  = "tehcyx/kind"
      version = "~> 0.8.0"
    }
    kubernetes = {
      source                = "hashicorp/kubernetes"
      version               = "~> 2.30.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.13.0"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.2.0"
    }
  }
}

# --- Kind provider: provision the cluster itself ---------------------------
provider "kind" {}

resource "kind_cluster" "dev" {
  name = "dev-cluster"

  # Пиннинг узловых образов: важно, чтобы они разумно соответствовали
  # бинарнику kind пользователя (см. комментарий к load_image ниже).
  node_image = "kindest/node:v1.30.0"

  kind_config {
    kind        = "Cluster"
    api_version = "kind.x-k8s.io/v1alpha4"

    # Небезопасный local registry: k8s-ноды ходят в него по docker-сети "kind".
# Используем стабильный IP (172.20.0.250), чтобы не зависеть от DNS: containerd
# резолвит registry напрямую по адресу. Паттерн — kind.sigs.k8s.io/docs/user/local-registry/
    containerd_config_patches = [
      <<-EOT
      [plugins."io.containerd.grpc.v1.cri".containerd]
        snapshotter = "overlayfs"
      [plugins."io.containerd.grpc.v1.cri".registry]
        [plugins."io.containerd.grpc.v1.cri".registry.mirrors."172.20.0.250:5000"]
          endpoint = ["http://172.20.0.250:5000"]
      EOT
    ]

    # 1 control-plane node
    node {
      role = "control-plane"
      kubeadm_config_patches = [
        "kind: InitConfiguration\nnodeRegistration:\n  kubeletExtraArgs:\n    node-labels: \"ingress-ready=true\"\n"
      ]
      extra_port_mappings {
        container_port = 80
        host_port      = 80
        protocol       = "TCP"
      }
      extra_port_mappings {
        container_port = 443
        host_port      = 443
        protocol       = "TCP"
      }
    }

    # 2 worker nodes (для HPA и распределения нагрузки)
    node {
      role = "worker"
    }
    node {
      role = "worker"
    }
  }
}

# --- Kubernetes provider: достучаться до только что созданного кластера------
# kind provider отдаёт готовый kubeconfig — пишем его на диск и подключаемся.
provider "kubernetes" {
  config_path = local.kubeconfig_file
}

# --- Helm provider: ставить charts в кластер --------------------------------
provider "helm" {
  kubernetes {
    config_path = local.kubeconfig_file
  }
}

locals {
  kubeconfig_file = "${path.module}/.kubeconfig"
}

resource "local_file" "kubeconfig" {
  content         = kind_cluster.dev.kubeconfig
  filename        = local.kubeconfig_file
  file_permission = "0600"
}

# --- Helm release: наш order-service ----------------------------------------
# Инфраструктура тянет образы из локального (insecure) registry "kind-registry:5000",
# который работает на docker-сети "kind" и доступен всем нодам кластера.
# Это штатный паттерн kind+registry (см. kind.sigs.k8s.io/docs/user/local-registry/).
resource "null_resource" "load_image" {
  depends_on = [kind_cluster.dev]

  provisioner "local-exec" {
    command = <<-EOT
      set -e
      # 1) Поднимаем локальный registry на docker-сети "kind" со стабильным IP.
      #    IP фиксирован, чтобы containerd в нодах ходил на него без DNS.
      if ! docker network inspect kind >/dev/null 2>&1; then
        docker network create kind >/dev/null
      fi
      if ! docker inspect kind-registry >/dev/null 2>&1; then
        docker run -d --name kind-registry \
          -p 127.0.0.1:5001:5000 \
          --network kind \
          --ip 172.20.0.250 \
          --restart=unless-stopped \
          registry:2 >/dev/null
      else
        docker network connect kind kind-registry 2>/dev/null || true
      fi
      # 2) Пушим образы в registry через host-порт 5001
      docker pull -q bitnamilegacy/postgresql:17.6.0-debian-12-r4 >/dev/null 2>&1 || true
      docker pull -q bitnamilegacy/redis:7.4.3-debian-12-r0 >/dev/null 2>&1 || true
      docker tag order-service:local 127.0.0.1:5001/order-service:local
      docker push 127.0.0.1:5001/order-service:local
      docker tag bitnamilegacy/postgresql:17.6.0-debian-12-r4 127.0.0.1:5001/bitnamilegacy/postgresql:17.6.0-debian-12-r4
      docker push 127.0.0.1:5001/bitnamilegacy/postgresql:17.6.0-debian-12-r4
      docker tag bitnamilegacy/redis:7.4.3-debian-12-r0 127.0.0.1:5001/bitnamilegacy/redis:7.4.3-debian-12-r0
      docker push 127.0.0.1:5001/bitnamilegacy/redis:7.4.3-debian-12-r0
    EOT
  }
}

resource "helm_release" "order_service" {
  name       = "order-service"
  namespace  = "default"
  chart      = "../../helm/order-service"

  set {
    name  = "image.repository"
    value = "172.20.0.250:5000/order-service"
  }
  set {
    name  = "image.tag"
    value = "local"
  }
  set {
    name  = "image.pullPolicy"
    value = "IfNotPresent"
  }
  # Bitnami-чарты собирают имя образа как
  #   global.image.registry + "/" + image.repository
  # поэтому registry выносим в global, repository — без префикса.
  set {
    name  = "global.image.registry"
    value = "172.20.0.250:5000"
  }
  set {
    name  = "postgresql.image.repository"
    value = "bitnamilegacy/postgresql"
  }
  set {
    name  = "postgresql.image.tag"
    value = "17.6.0-debian-12-r4"
  }
  set {
    name  = "redis.image.repository"
    value = "bitnamilegacy/redis"
  }
  set {
    name  = "redis.image.tag"
    value = "7.4.3-debian-12-r0"
  }
  set {
    name  = "global.security.allowInsecureImages"
    value = "true"
  }

  depends_on = [kind_cluster.dev, null_resource.load_image]
}

output "kubeconfig_command" {
  value = "kind export kubeconfig --name ${kind_cluster.dev.name}"
}

output "cluster_name" {
  value = kind_cluster.dev.name
}