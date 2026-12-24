#!/usr/bin/env bash
# Run on the master. Usage: ./check_cluster.sh [expected_workers]  (default 4)
EXPECT=${1:-4}
DN=$(hdfs dfsadmin -report 2>/dev/null | grep -i 'Live datanodes' | grep -o '[0-9]\+' | head -1)
NM=$(yarn node -list -states RUNNING 2>/dev/null | grep -i 'Total Nodes' | grep -o '[0-9]\+' | tail -1)
echo "Live datanodes : ${DN:-0} (expected $EXPECT)"
echo "Running NMs    : ${NM:-0} (expected $EXPECT)"
echo "Block size     : $(hdfs getconf -confKey dfs.blocksize) bytes"
echo "Replication    : $(hdfs getconf -confKey dfs.replication)"
echo "NM memory (MB) : $(hdfs getconf -confKey yarn.nodemanager.resource.memory-mb 2>/dev/null || echo see yarn-site.xml)"
if [ "${DN:-0}" = "$EXPECT" ] && [ "${NM:-0}" = "$EXPECT" ]; then echo "CLUSTER OK"; else echo "CLUSTER NOT READY (wait 30-60 s and retry, or check logs)"; exit 1; fi
