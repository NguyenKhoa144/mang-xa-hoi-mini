# shellcheck shell=bash
# Hàm dùng chung cho scripts/cluster/*.sh (source, không chạy trực tiếp).
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CLUSTER_ENV="${CLUSTER_ENV:-$ROOT/docker/cluster.env}"
[ -f "$CLUSTER_ENV" ] || { echo "!! Chưa có $CLUSTER_ENV -> cp docker/cluster.env.example docker/cluster.env" >&2; exit 1; }
# file cấu hình do người dùng tạo, shellcheck không đọc trước được
set -a
# shellcheck disable=SC1090,SC1091
. "$CLUSTER_ENV"
set +a
MONGO_IMAGE="${MONGO_IMAGE:-mongo:8.0}"
TS=$(date '+%Y%m%d_%H%M%S')   # dùng trong các script source file này
export TS
mkdir -p "$ROOT/docs/test-log"

port() { local v="NODE$1_$2_PORT"; echo "${!v}"; }        # port 2 RSA -> 27118 (chế độ A)
addr() { local v="NODE$1_ADDR"; echo "${!v}"; }

# mongosh trong container của chính máy này (dùng cho khởi tạo: localhost exception)
#   lx <node> <role> <port> [--auth] <js>
lx() {
  local n=$1 role=$2 p=$3; shift 3
  local auth=()
  if [ "$1" = "--auth" ]; then auth=(-u "$MONGO_ADMIN_USER" -p "$MONGO_ADMIN_PASSWORD" --authenticationDatabase admin); shift; fi
  # ${auth[@]+...}: bash 3.2 của macOS báo "unbound variable" với mảng rỗng khi bật set -u
  docker exec -i "node$n-$role" mongosh --quiet --port "$p" ${auth[@]+"${auth[@]}"} --eval "$1"
}

# mongosh "máy khách": container tạm, phân giải node1..3 giống các node -> chạy được từ máy bất kỳ
#   client <uri> <js>
client() {
  docker run --rm -i --add-host "node1:$NODE1_ADDR" --add-host "node2:$NODE2_ADDR" --add-host "node3:$NODE3_ADDR" \
    "$MONGO_IMAGE" mongosh --quiet "$1" --eval "$2"
}
admin_uri() { # admin_uri <hosts> [rsName]
  local q="authSource=admin"; [ -n "${2:-}" ] && q+="&replicaSet=$2"
  echo "mongodb://$MONGO_ADMIN_USER:$MONGO_ADMIN_PASSWORD@$1/?$q"
}
rs_hosts() { # rs_hosts RSA -> node1:27018,node2:27118,node3:27218
  echo "node1:$(port 1 "$1"),node2:$(port 2 "$1"),node3:$(port 3 "$1")"
}
mongos_hosts() { echo "node1:$(port 1 MONGOS),node2:$(port 2 MONGOS),node3:$(port 3 MONGOS)"; }
