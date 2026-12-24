#!/usr/bin/env bash
# Generates Hadoop config from environment variables, then starts the daemons.
#   ROLE          master | worker                     (required)
#   MASTER_HOST   hostname or IP of the master        (required)
#   NODE_IP       this node's IP (needed when using host networking on VMs)
#   REPLICATION   HDFS replication factor              (default 2)
#   NM_MEMORY_MB  memory YARN may use on each worker   (default 2048)
#   NM_VCORES     vcores advertised by each worker     (default 2)
set -euo pipefail

ROLE=${ROLE:?ROLE must be master or worker}
MASTER_HOST=${MASTER_HOST:?MASTER_HOST is required}
NODE_IP=${NODE_IP:-}
REPLICATION=${REPLICATION:-2}
NM_MEMORY_MB=${NM_MEMORY_MB:-2048}
NM_VCORES=${NM_VCORES:-2}
CONF=${HADOOP_CONF_DIR:-/opt/hadoop/etc/hadoop}
DATA=${DATA_DIR:-/data}

prop()  { printf '  <property><name>%s</name><value>%s</value></property>\n' "$1" "$2"; }
begin() { printf '<?xml version="1.0"?>\n<configuration>\n'; }
end()   { printf '</configuration>\n'; }

mkdir -p "$CONF"

{ begin
  prop fs.defaultFS "hdfs://${MASTER_HOST}:9000"
  prop hadoop.tmp.dir "${DATA}/tmp"
  end; } > "$CONF/core-site.xml"

{ begin
  prop dfs.replication "$REPLICATION"
  prop dfs.blocksize 134217728
  prop dfs.permissions.enabled false
  prop dfs.namenode.name.dir "file://${DATA}/nn"
  prop dfs.datanode.data.dir "file://${DATA}/dn"
  prop dfs.namenode.rpc-bind-host 0.0.0.0
  prop dfs.namenode.http-address 0.0.0.0:9870
  prop dfs.namenode.datanode.registration.ip-hostname-check false
  [ -n "$NODE_IP" ] && prop dfs.datanode.hostname "$NODE_IP"
  end; } > "$CONF/hdfs-site.xml"

{ begin
  prop yarn.resourcemanager.hostname "$MASTER_HOST"
  prop yarn.resourcemanager.bind-host 0.0.0.0
  prop yarn.nodemanager.aux-services mapreduce_shuffle
  prop yarn.nodemanager.resource.memory-mb "$NM_MEMORY_MB"
  prop yarn.nodemanager.resource.cpu-vcores "$NM_VCORES"
  prop yarn.scheduler.minimum-allocation-mb 256
  prop yarn.scheduler.maximum-allocation-mb "$NM_MEMORY_MB"
  prop yarn.nodemanager.pmem-check-enabled false
  prop yarn.nodemanager.vmem-check-enabled false
  prop yarn.log-aggregation-enable false
  [ -n "$NODE_IP" ] && prop yarn.nodemanager.hostname "$NODE_IP"
  end; } > "$CONF/yarn-site.xml"

{ begin
  prop mapreduce.framework.name yarn
  prop yarn.app.mapreduce.am.env HADOOP_MAPRED_HOME=/opt/hadoop
  prop mapreduce.map.env HADOOP_MAPRED_HOME=/opt/hadoop
  prop mapreduce.reduce.env HADOOP_MAPRED_HOME=/opt/hadoop
  prop yarn.app.mapreduce.am.resource.mb 512
  prop yarn.app.mapreduce.am.command-opts -Xmx384m
  prop mapreduce.map.memory.mb 512
  prop mapreduce.map.java.opts -Xmx384m
  prop mapreduce.reduce.memory.mb 1024
  prop mapreduce.reduce.java.opts -Xmx768m
  end; } > "$CONF/mapred-site.xml"

# Small cluster: allow the MapReduce AM to use up to half of the memory.
{ begin
  prop yarn.scheduler.capacity.maximum-applications 10000
  prop yarn.scheduler.capacity.maximum-am-resource-percent 0.5
  prop yarn.scheduler.capacity.resource-calculator org.apache.hadoop.yarn.util.resource.DefaultResourceCalculator
  prop yarn.scheduler.capacity.root.queues default
  prop yarn.scheduler.capacity.root.default.capacity 100
  prop yarn.scheduler.capacity.root.default.user-limit-factor 1
  prop yarn.scheduler.capacity.root.default.maximum-capacity 100
  prop yarn.scheduler.capacity.root.default.state RUNNING
  prop yarn.scheduler.capacity.root.default.acl_submit_applications '*'
  prop yarn.scheduler.capacity.root.default.acl_administer_queue '*'
  end; } > "$CONF/capacity-scheduler.xml"

{ echo "export JAVA_HOME=${JAVA_HOME}"
  echo "export HADOOP_HEAPSIZE_MAX=512m"; } >> "$CONF/hadoop-env.sh"

[ "${GENERATE_ONLY:-0}" = "1" ] && { echo "config generated in $CONF"; exit 0; }

export HDFS_NAMENODE_USER=root HDFS_DATANODE_USER=root HDFS_SECONDARYNAMENODE_USER=root
export YARN_RESOURCEMANAGER_USER=root YARN_NODEMANAGER_USER=root

mkdir -p "$DATA"/nn "$DATA"/dn "$DATA"/tmp "$HADOOP_HOME/logs"
touch "$HADOOP_HOME/logs/entrypoint.log"

case "$ROLE" in
  master)
    [ -d "$DATA/nn/current" ] || hdfs namenode -format -force -nonInteractive
    hdfs --daemon start namenode
    yarn --daemon start resourcemanager
    ;;
  worker)
    until (exec 3<>"/dev/tcp/${MASTER_HOST}/9000") 2>/dev/null; do
      echo "waiting for namenode at ${MASTER_HOST}:9000"; sleep 3
    done
    hdfs --daemon start datanode
    yarn --daemon start nodemanager
    ;;
  *) echo "unknown ROLE: $ROLE"; exit 1 ;;
esac

echo "$ROLE started"
sleep 5
exec tail -F "$HADOOP_HOME"/logs/*.log
