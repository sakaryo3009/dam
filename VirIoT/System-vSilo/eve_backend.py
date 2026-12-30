from eve import Eve
from eve.methods.post import post
from eve.methods.post import post_internal
import json


def remove_secret_fields(resource, response):
    del(response['_etag'])
    del(response['_created'])
    del(response['_updated'])
    # remove @context if it exists
    response.pop("@context", None)
    del(response['_id'])

def remove_secret_fields_in_list(resource, response):
    for item in response['_items']:
        remove_secret_fields(resource, item)




def materialize_latestentities_via_aggregation(request, payload):
    app.data.driver.db.entities.aggregate(latestentities_pipeline)

# we group by NGSI-LD "id", hence it has to be assigned to the _id pivot of the group.
# $$ROOT to keep the whole document per each name followed by $replaceRoot to promote the document to the top.
# https://stackoverflow.com/questions/52566913/how-to-group-in-mongodb-and-return-all-fields-in-result
latestentities_pipeline = [
    # oldest first, normal direction sorting
    {"$sort" : {"_created":1}},
    # group them based on the same NGSI-LD id.
    # then, either pick fields from first, so that basically id will always
    # stay the same (the ObjectID of the first inserted item), hence
    # the merge will overwrite the ones with same id,
    # OR let the merge create new ObjectIds everytime and use the "parkingsite" NGSI-LD id
    # as reference for overwriting during the merge.
    # I prefer the second option, so that _Created and _updated are the ones from the last
    # individual.
    # OR coalesce them by merging them, so that whenever fields are different, the are
    # retained: the last one (based on sorting) is retained  
    {"$group" : {"_id":"$id", "doc":{"$mergeObjects":"$$ROOT"}}},
    {"$replaceRoot":{"newRoot":"$doc"}},
    {"$project":{"_id":0}},
    {"$set":{"_id":"$id"}},
    {"$unset":["_etag"]},
    {"$merge":"latestentities"},
]




def push_systemvthings_locally(request, payload):
    itms = json.loads(payload.get_data()).get('_items')
    for itm in itms:
        itm["id"] = itm["id"].replace("/", ":")
    with app.test_request_context():
        post_internal('batchentitiesUpdatePOSTendpoint', itms)
        # i have to materialize redundantly here because the hook is not fired
        # when using the post_internal. And the call to db requires the context
        app.data.driver.db.entities.aggregate(latestentities_pipeline)




app = Eve()

app.on_fetched_item += remove_secret_fields
app.on_fetched_resource += remove_secret_fields_in_list


# we now want to trigger the aggegation that creates the "materialized view" named
# latestentities, AFTER each time items are inserted, updated, replaced, deleted into the entities collection
app.on_post_POST_entitiesPOSTDELETEendpoint += materialize_latestentities_via_aggregation
app.on_post_POST_entitiesPOSTattrsendpoint += materialize_latestentities_via_aggregation


# here we push into a local collection whatever we GET from the remote
# system database vthings endpoint. So, whenever we get, we push them locally
app.on_post_GET_systemvthingsendpoint += push_systemvthings_locally



# we can use the following to customize connection to cluster system database
app.config.update({"SYSMONGO_PORT": 30219})



mongo = app.data.driver
with app.app_context():

    mongo.db.drop_collection("entities")
    mongo.db.create_collection("entities", capped=True, size=5242880)
    mongo.db.entities.create_index([("location.value", "2dsphere")])
    mongo.db.drop_collection("latestentities")
    mongo.db.create_collection("latestentities")
    mongo.db.latestentities.create_index([("location.value", "2dsphere")])


    # the available types view is constructed on top of the latestentities view,
    # so that if a novel entity has replaced an old instance of the same Entity
    # and the new one does not have a specific Attribute, it will not show up in the types.
    # Also, if the new Entity was produced by a different vThing, then the old vThing
    # will not show uo inside the type.
    mongo.db.drop_collection("types_view")
    mongo.db.create_collection(
        'types_view',
        # we make it on entities so as to exploit the whole history and grouping
        # multi-relationships with many vthings
        viewOn='entities',
        pipeline=[
            # first thing: filter out those of type "viriotVThing"
            {"$match" : {"type":{"$ne":"viriotVThing"}}},

            # seek vthings within the same entities collection
            # that this entity is related to
            {
                "$lookup":
                    {
                        "from": "latestentities",
                        ###"localField": "generatedByVThing.object",
                        ###"foreignField": "id",
                        "let": { "object": "$generatedByVThing.object" },
                        "pipeline": [
                            { "$match": { "$expr": { "$eq": [ "$id",  "$$object" ] } } },
                            { "$project": { "_created": 0, "_id": 0, "_updated": 0, "type": 0 } }
                        ],
                        "as": "vthing_info",
                    }
            },

            # oldest first, normal direction sorting, so that the typeenity's _created will be the _created
            # of the oldest entity, and typeentity's _updated will be the _updated of the newest entity
            {"$sort" : {"_created":1}},
            {"$group" : {
                "_id":"$type",
                #"tempid":{"$last":"$_id"}, # _id will be the _id of the newest entity
                "tempid":{"$last":"$type"}, # this if we want _id=Vehicle
                "_updated":{"$last":"$_updated"},
                "_created":{"$first":"$_created"},
                #"_etag":{"$last":"$_etag"}, # EVE takes care of this
                # the vthingid Property of the Entity that represents an EntityType will be a multi-attribute one,
                # because the same type can be produced by several different vThings.
                # the $addToSet already gives back an array.
                "vthingsGeneratingThisType":{"$addToSet":{
                    "type":"Property",
                    # we take first element of the array vthing_info, because vthing_info is the array generated by the lookup
                    # (which only has one matching element in it)
                    "value":{"$arrayElemAt":["$vthing_info",0]},
                    "datasetId":{"$arrayElemAt":["$vthing_info.id",0]}
                }},
                ### THIS SOLUTION IF decided to use one single Property with array of values instead
                ###"tempvthingid":{"$addToSet":"$vthingid.value"},
                "setOfId":{"$addToSet" : "$id"},
            }},

            # do show vthingsGeneratingThisType if it has collected some vthings, i.e. if $type of vthingsGeneratingThisType.value (first elem)
            # is not "missing" , then include. Otherwise $$REMOVE
            { "$project": {
                "_id":1,
                "tempid":1,
                "_updated":1,
                "_created":1,
                "count":1,
                "setOfId":1,
                "vthingsGeneratingThisType": { "$cond": [{ "$ne": [ {"$type":{"$arrayElemAt":["$vthingsGeneratingThisType.value",0]}}, "missing" ] }, "$vthingsGeneratingThisType", "$$REMOVE" ] }
            }},

            # copy the _id aggregation pivot, which is the measurement type, into a new NGSI-LD "id" field
            {"$set": { "id":"$_id" } },
            # the NGSI-LD type of this kind of typeentities is a meta-type representing the notion of NGSI-LD Entities' type
            {"$set": { "type":"EntityType" } },
            # rename the tempid to _id
            {"$set": { "_id":"$tempid" } },
            {"$unset" : [ "tempid" ] },
            # reshape the count aggregator into a proper NGSI-LD Property
            {"$set": {"howManyEntitiesHaveThisType":{"type":"Property","value":{"$size":"$setOfId"}}}},
            {"$unset" : [ "setOfId" ] },
            ### THIS SOLUTION IF the tempvthingid too
            ###{"$set": {"generatedByVThings":{"type":"Property","value":"$tempvthingid"}}},
            ###{"$unset" : [ "tempvthingid" ] },
            #{"$unset" : [ "_created", "_updated", "_etag", "_id", "@context" ] }
        ]
    )



    mongo.db.drop_collection("attributes_view")
    mongo.db.create_collection(
        'attributes_view',
        viewOn='latestentities',
        pipeline=[
            #{"$unset" : [ "id", "_created", "_updated", "_etag", "_id", "@context" ] },
            {
                '$project': {
                    # preserve some fields at the upper level, which will end up replicated
                    # into each little unwinded document
                    '_created': 1,
                    '_updated': 1,
                    'type': 1,
                    #'vthingid': 1,
                    'x': {
                        '$objectToArray': '$$CURRENT'
                    }
                }
            },
            # create each little unwinded
            # document x, representing the attribute as a self-standing sub-object.
            # The unwind operation generates _id ObectIds for them??
            {'$unwind': '$x'},
            # now remove all little unwinded documents that do not represent
            # attributes we want to groupby
            {
                '$match': {
                    '$and':[
                        {'x.k': {'$ne': '_id'}},
                        {'x.k': {'$ne': '_created'}},
                        {'x.k': {'$ne': '_updated'}},
                        {'x.k': {'$ne': '_etag'}},
                        {'x.k': {'$ne': 'id'}},
                        {'x.k': {'$ne': '@context'}},
                        {'x.k': {'$ne': 'type'}},
                        #{'x.k': {'$ne': 'vthingid'}}
                    ]
                }
            },
            # sort them so the _created of each attribute from the $last will make sense
            {"$sort" : {"_created":1}},
            {"$group" : {
                # groupby the attribute name, which is the .k key of each little unwinded
                # document x, representing the attribute as a self-standing sub-object
                "_id":"$x.k",
                #"tempid":{"$last":"$_id"}, # this if we want _id=ObjectID(BLABLA), but it creates duplicates
                "tempid":{"$last":"$x.k"}, # this if we want _id=brandName
                "_updated":{"$last":"$_updated"},
                "_created":{"$first":"$_created"},
                "tempReferencedByType":{"$addToSet":"$type"},
                #"tempReferencedByVthing":{"$addToSet":"$vthingid.value"},
                "count":{"$sum" : 1},
            }},
            # copy the _id aggregation pivot, which is the attribute name, into a new NGSI-LD "id" field
            {"$set": { "id":"$_id" } },
            # the NGSI-LD type of this kind of attributeentities is a meta-type representing the notion of NGSI-LD Entities' attribute
            {"$set": { "type":"EntityAttribute" } },
            # rename the tempid to _id
            {"$set": { "_id":"$tempid" } },
            {"$unset" : [ "tempid" ] },
            # reshape the count aggregator into a proper NGSI-LD Property
            {"$set": {"count":{"type":"Property","value":"$count"}}},
            # and the others too
            {"$set": {"usedByEntityTypes":{"type":"Property","value":"$tempReferencedByType"}}},
            #{"$set": {"generatedByVThings":{"type":"Property","value":"$tempReferencedByVthing"}}},
            {"$unset" : [ "tempReferencedByType" ] },
        ]
    )



    mongo.db.drop_collection("temporalentities_view")
    mongo.db.create_collection(
        'temporalentities_view',
        viewOn='entities',
        # we group by NGSI-LD "id", it has to be assigned to the _id pivot of the group.
        pipeline=[
            # group them based on the same NGSI-LD id, and keep id and type from the last.
            {"$group" : {
                "_id":"$id",
                "id":{"$last":"$id"},
                "type":{"$last":"$type"},
                "temporalarray":{
                    #push all fields (using $$ROOT), but exclude some
                    "$push": {
                        # (last stage of the push expression stages here we convert back the array to a document (i.e. to an object))
                        "$arrayToObject": {
                            # Rational is to apply a filter to the array obtained by converting the document to array of {"k","v"} pairs
                            "$filter": {
                                "input": { "$objectToArray": "$$ROOT" },
                                "as": "field",
                                # here we match the condition that a field's key must be NE (not equal) to all
                                # all of unwanted fields, in order for the inclusion condition of the filter
                                # to be true
                                "cond": { "$and": [
                                    { "$ne": [ "$$field.k", "id" ] },
                                    { "$ne": [ "$$field.k", "_etag" ] },
                                    { "$ne": [ "$$field.k", "@context" ] },
                                    { "$ne": [ "$$field.k", "_updated" ] },
                                    { "$ne": [ "$$field.k", "type" ] }
                                ] }
                            }
                        }
                    }
                }
            }
            },
        ]
    )

#ここから追加点
# ========== Fabric統合機能（エラーハンドリング強化版） ==========

import hashlib
import subprocess
import threading
import time
import logging
from queue import Queue, Empty
from datetime import datetime
from collections import namedtuple
import json
import os
from enum import Enum

# ログ設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class FabricStatus(Enum):
    """Fabric送信ステータス"""
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"
    RETRY = "retry"
    ABANDONED = "abandoned"

class FabricConfig:
    """Fabric設定管理"""
    
    def __init__(self):
        # 基本設定（環境変数から読み込み可能）
        self.fabric_dir = os.getenv("FABRIC_DIR", "/home/vagrant/hyperledger-fabric/fabric-samples/test-network")
        self.fabric_channel = os.getenv("FABRIC_CHANNEL", "mychannel")
        self.fabric_chaincode = os.getenv("FABRIC_CHAINCODE", "iot_chaincode")
        
        # 再試行設定
        self.max_retries = int(os.getenv("FABRIC_MAX_RETRIES", "3"))
        self.retry_delay = int(os.getenv("FABRIC_RETRY_DELAY", "5"))  # 秒
        self.retry_backoff = float(os.getenv("FABRIC_RETRY_BACKOFF", "2.0"))  # 指数バックオフ
        
        # キュー設定
        self.max_queue_size = int(os.getenv("FABRIC_QUEUE_SIZE", "1000"))
        self.batch_size = int(os.getenv("FABRIC_BATCH_SIZE", "10"))
        self.process_timeout = int(os.getenv("FABRIC_PROCESS_TIMEOUT", "30"))
        
        # 監視設定
        self.health_check_interval = int(os.getenv("FABRIC_HEALTH_CHECK", "60"))  # 秒
        self.enable_metrics = os.getenv("FABRIC_ENABLE_METRICS", "true").lower() == "true"

# ポインタデータ構造
FabricPointer = namedtuple('FabricPointer', [
    'id', 'data', 'created_at', 'retry_count', 'status', 'error_message'
])

class FabricMetrics:
    """Fabric統合メトリクス"""
    
    def __init__(self):
        self.reset_metrics()
    
    def reset_metrics(self):
        """メトリクスをリセット"""
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
        self.retried_requests = 0
        self.abandoned_requests = 0
        self.queue_size = 0
        self.last_success_time = None
        self.last_error_time = None
        self.last_error_message = None
    
    def record_request(self):
        """リクエスト送信を記録"""
        self.total_requests += 1
    
    def record_success(self):
        """成功を記録"""
        self.successful_requests += 1
        self.last_success_time = datetime.now()
    
    def record_failure(self, error_message):
        """失敗を記録"""
        self.failed_requests += 1
        self.last_error_time = datetime.now()
        self.last_error_message = error_message
    
    def record_retry(self):
        """再試行を記録"""
        self.retried_requests += 1
    
    def record_abandon(self):
        """破棄を記録"""
        self.abandoned_requests += 1
    
    def get_stats(self):
        """統計情報を取得"""
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "retried_requests": self.retried_requests,
            "abandoned_requests": self.abandoned_requests,
            "success_rate": self.successful_requests / max(self.total_requests, 1) * 100,
            "queue_size": self.queue_size,
            "last_success_time": self.last_success_time.isoformat() if self.last_success_time else None,
            "last_error_time": self.last_error_time.isoformat() if self.last_error_time else None,
            "last_error_message": self.last_error_message
        }

class FabricPointerManager:
    """vSilo統合Fabricポインタマネージャー（エラーハンドリング強化版）"""
    
    def __init__(self, config=None):
        self.config = config or FabricConfig()
        self.metrics = FabricMetrics()
        
        # キューとスレッド管理
        self.pointer_queue = Queue(maxsize=self.config.max_queue_size)
        self.retry_queue = Queue(maxsize=self.config.max_queue_size)
        self.running = True
        
        # ワーカースレッド
        self.worker_threads = []
        self.retry_thread = None
        self.health_check_thread = None
        
        # 初期化
        self._initialize()
    
    def _initialize(self):
        """初期化処理"""
        try:
            self.setup_fabric_env()
            self._start_worker_threads()
            self._start_health_check()
            logger.info("🔗 Fabric統合機能が正常に初期化されました")
        except Exception as e:
            logger.error(f"❌ Fabric統合機能の初期化に失敗: {e}")
            raise
    
    def setup_fabric_env(self):
        """Fabric環境変数を設定"""
        try:
            fabric_env = {
                "PATH": f"{self.config.fabric_dir}/../bin:{os.environ.get('PATH', '')}",
                "FABRIC_CFG_PATH": f"{self.config.fabric_dir}/../config/",
                "CORE_PEER_TLS_ENABLED": "true",
                "CORE_PEER_LOCALMSPID": "Org1MSP",
                "CORE_PEER_TLS_ROOTCERT_FILE": f"{self.config.fabric_dir}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
                "CORE_PEER_MSPCONFIGPATH": f"{self.config.fabric_dir}/organizations/peerOrganizations/org1.example.com/users/Admin@org1.example.com/msp",
                "CORE_PEER_ADDRESS": "localhost:7051"
            }
            
            os.environ.update(fabric_env)
            
            # 重要なファイルの存在確認
            required_files = [
                fabric_env["CORE_PEER_TLS_ROOTCERT_FILE"],
                fabric_env["CORE_PEER_MSPCONFIGPATH"]
            ]
            
            for file_path in required_files:
                if not os.path.exists(file_path):
                    raise FileNotFoundError(f"必要なFabricファイルが見つかりません: {file_path}")
            
            logger.info("✅ Fabric環境設定完了")
            
        except Exception as e:
            logger.error(f"❌ Fabric環境設定エラー: {e}")
            raise
    
    def _start_worker_threads(self):
        """ワーカースレッドを開始"""
        try:
            # メインワーカースレッド
            worker_thread = threading.Thread(target=self._process_pointer_queue, name="FabricWorker")
            worker_thread.daemon = True
            worker_thread.start()
            self.worker_threads.append(worker_thread)
            
            # 再試行専用スレッド
            self.retry_thread = threading.Thread(target=self._process_retry_queue, name="FabricRetryWorker")
            self.retry_thread.daemon = True
            self.retry_thread.start()
            
            logger.info("✅ ワーカースレッド開始完了")
            
        except Exception as e:
            logger.error(f"❌ ワーカースレッド開始エラー: {e}")
            raise
    
    def _start_health_check(self):
        """ヘルスチェックスレッドを開始"""
        try:
            self.health_check_thread = threading.Thread(target=self._health_check_loop, name="FabricHealthCheck")
            self.health_check_thread.daemon = True
            self.health_check_thread.start()
            
            logger.info("✅ ヘルスチェック開始完了")
            
        except Exception as e:
            logger.error(f"❌ ヘルスチェック開始エラー: {e}")
    
    def create_pointer(self, entity_data):
        """エンティティ用ポインタを作成"""
        try:
            # viriotVThingタイプは除外
            if entity_data.get("type") == "viriotVThing":
                return
            
            entity_id = entity_data.get("id", "")
            entity_type = entity_data.get("type", "unknown")
            
            # ポインタID生成
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S_%f")
            safe_id = entity_id.replace("urn:ngsi-ld:", "").replace(":", "_").replace("/", "_")
            pointer_id = f"ptr_{safe_id}_{timestamp}"
            
            # データハッシュ計算
            clean_data = {k: v for k, v in entity_data.items() 
                         if not k.startswith('_') and k != '@context'}
            json_str = json.dumps(clean_data, sort_keys=True, separators=(',', ':'))
            data_hash = hashlib.sha256(json_str.encode('utf-8')).hexdigest()
            
            # ポインタ構造
            pointer_data = {
                "id": pointer_id,
                "docType": "VirIoTDataPointer",
                "originalEntityId": entity_id,
                "originalEntityType": entity_type,
                "dataLocation": f"http://localhost:9090/ngsi-ld/v1/entities/{entity_id}",
                "dataHash": data_hash,
                "timestamp": datetime.now().isoformat() + "Z"
            }
            
            # FabricPointerオブジェクト作成
            pointer = FabricPointer(
                id=pointer_id,
                data=pointer_data,
                created_at=datetime.now(),
                retry_count=0,
                status=FabricStatus.PENDING,
                error_message=None
            )
            
            # キューに追加（キューが満杯の場合は警告）
            try:
                self.pointer_queue.put(pointer, timeout=1)
                self.metrics.queue_size = self.pointer_queue.qsize()
                logger.debug(f"📍 ポインタ作成完了: {entity_id}")
            except:
                logger.warning(f"⚠️ キューが満杯のため、ポインタを破棄: {entity_id}")
                self.metrics.record_abandon()
                
        except Exception as e:
            logger.error(f"❌ ポインタ作成エラー: {e}")
            self.metrics.record_failure(str(e))
    
    def _process_pointer_queue(self):
        """メインキューを処理"""
        logger.info("🔄 Fabricポインタ処理開始")
        
        while self.running:
            try:
                pointer = self.pointer_queue.get(timeout=1)
                self.metrics.queue_size = self.pointer_queue.qsize()
                
                # 送信処理
                success, error_message = self._send_to_fabric(pointer)
                
                if success:
                    logger.info(f"✅ Fabric送信成功: {pointer.data['originalEntityId']}")
                    self.metrics.record_success()
                else:
                    logger.warning(f"❌ Fabric送信失敗: {pointer.data['originalEntityId']} - {error_message}")
                    self.metrics.record_failure(error_message)
                    
                    # 再試行キューに追加
                    retry_pointer = pointer._replace(
                        status=FabricStatus.RETRY,
                        error_message=error_message
                    )
                    
                    try:
                        self.retry_queue.put(retry_pointer, timeout=1)
                        self.metrics.record_retry()
                    except:
                        logger.error(f"❌ 再試行キューが満杯: {pointer.data['originalEntityId']}")
                        self.metrics.record_abandon()
                
                self.pointer_queue.task_done()
                
            except Empty:
                continue
            except Exception as e:
                logger.error(f"❌ ポインタ処理エラー: {e}")
                self.metrics.record_failure(str(e))
    
    def _process_retry_queue(self):
        """再試行キューを処理"""
        logger.info("🔄 再試行処理開始")
        
        while self.running:
            try:
                pointer = self.retry_queue.get(timeout=1)
                
                # 最大再試行回数チェック
                if pointer.retry_count >= self.config.max_retries:
                    logger.error(f"❌ 最大再試行回数を超過、破棄: {pointer.data['originalEntityId']}")
                    self.metrics.record_abandon()
                    continue
                
                # 再試行遅延（指数バックオフ）
                delay = self.config.retry_delay * (self.config.retry_backoff ** pointer.retry_count)
                time.sleep(delay)
                
                # 再試行
                success, error_message = self._send_to_fabric(pointer)
                
                if success:
                    logger.info(f"✅ 再試行成功: {pointer.data['originalEntityId']} (試行回数: {pointer.retry_count + 1})")
                    self.metrics.record_success()
                else:
                    # 再試行回数を増やして再度キューに追加
                    retry_pointer = pointer._replace(
                        retry_count=pointer.retry_count + 1,
                        error_message=error_message
                    )
                    
                    try:
                        self.retry_queue.put(retry_pointer, timeout=1)
                        logger.info(f"🔄 再試行予定: {pointer.data['originalEntityId']} (試行回数: {retry_pointer.retry_count})")
                    except:
                        logger.error(f"❌ 再試行キューが満杯、破棄: {pointer.data['originalEntityId']}")
                        self.metrics.record_abandon()
                
                self.retry_queue.task_done()
                
            except Empty:
                continue
            except Exception as e:
                logger.error(f"❌ 再試行処理エラー: {e}")
    
    def _send_to_fabric(self, pointer):
        """ポインタをFabricに送信"""
        try:
            self.metrics.record_request()
            
            json_str = json.dumps(pointer.data).replace('"', '\\"')
            
            cmd = [
                "peer", "chaincode", "invoke",
                "-o", "localhost:7050",
                "--ordererTLSHostnameOverride", "orderer.example.com",
                "--tls",
                "--cafile", f"{self.config.fabric_dir}/organizations/ordererOrganizations/example.com/orderers/orderer.example.com/msp/tlscacerts/tlsca.example.com-cert.pem",
                "-C", self.config.fabric_channel,
                "-n", self.config.fabric_chaincode,
                "--peerAddresses", "localhost:7051",
                "--tlsRootCertFiles", f"{self.config.fabric_dir}/organizations/peerOrganizations/org1.example.com/peers/peer0.org1.example.com/tls/ca.crt",
                "--peerAddresses", "localhost:9051",
                "--tlsRootCertFiles", f"{self.config.fabric_dir}/organizations/peerOrganizations/org2.example.com/peers/peer0.org2.example.com/tls/ca.crt",
                "-c", f'{{"function":"CreateAsset","Args":["{json_str}"]}}'
            ]
            
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                cwd=self.config.fabric_dir,
                timeout=self.config.process_timeout
            )
            
            if result.returncode == 0:
                return True, None
            else:
                error_msg = f"コマンド実行エラー (終了コード: {result.returncode}): {result.stderr}"
                return False, error_msg
                
        except subprocess.TimeoutExpired:
            return False, "タイムアウトエラー"
        except FileNotFoundError:
            return False, "peer コマンドが見つかりません"
        except Exception as e:
            return False, f"送信エラー: {str(e)}"
    
    def _health_check_loop(self):
        """ヘルスチェックループ"""
        logger.info("🏥 ヘルスチェック開始")
        
        while self.running:
            try:
                time.sleep(self.config.health_check_interval)
                
                if self.config.enable_metrics:
                    stats = self.metrics.get_stats()
                    logger.info(f"📊 統計情報: {stats}")
                
                # キューサイズ監視
                if self.pointer_queue.qsize() > self.config.max_queue_size * 0.8:
                    logger.warning(f"⚠️ メインキューサイズが警告レベル: {self.pointer_queue.qsize()}")
                
                if self.retry_queue.qsize() > self.config.max_queue_size * 0.8:
                    logger.warning(f"⚠️ 再試行キューサイズが警告レベル: {self.retry_queue.qsize()}")
                
                # 成功率監視
                stats = self.metrics.get_stats()
                if stats["success_rate"] < 50 and stats["total_requests"] > 10:
                    logger.warning(f"⚠️ 成功率が低下: {stats['success_rate']:.1f}%")
                
            except Exception as e:
                logger.error(f"❌ ヘルスチェックエラー: {e}")
    
    def get_status(self):
        """現在のステータスを取得"""
        return {
            "running": self.running,
            "queue_sizes": {
                "main": self.pointer_queue.qsize(),
                "retry": self.retry_queue.qsize()
            },
            "metrics": self.metrics.get_stats(),
            "config": {
                "max_retries": self.config.max_retries,
                "retry_delay": self.config.retry_delay,
                "max_queue_size": self.config.max_queue_size
            }
        }
    
    def shutdown(self):
        """シャットダウン処理"""
        logger.info("🛑 Fabric統合機能をシャットダウン中...")
        
        self.running = False
        
        # キューの処理完了を待機
        try:
            self.pointer_queue.join()
            self.retry_queue.join()
        except:
            pass
        
        # 統計情報出力
        if self.config.enable_metrics:
            final_stats = self.metrics.get_stats()
            logger.info(f"📊 最終統計情報: {final_stats}")
        
        logger.info("✅ Fabric統合機能シャットダウン完了")

# グローバルインスタンス作成
try:
    fabric_manager = FabricPointerManager()
except Exception as e:
    logger.error(f"❌ Fabric統合機能の初期化に失敗: {e}")
    fabric_manager = None

# フック関数定義
def fabric_hook_entity_creation(request, payload):
    """エンティティ作成時のFabricフック"""
    if fabric_manager is None:
        return
    
    try:
        # payloadからデータを取得
        if hasattr(payload, 'get_json'):
            entity_data = payload.get_json()
        else:
            entity_data = json.loads(payload.get_data().decode('utf-8'))
        
        fabric_manager.create_pointer(entity_data)
        
    except Exception as e:
        logger.error(f"❌ Fabricフックエラー: {e}")

def fabric_hook_batch_update(request, payload):
    """バッチ更新時のFabricフック"""
    if fabric_manager is None:
        return
    
    try:
        batch_data = json.loads(payload.get_data().decode('utf-8'))
        
        if isinstance(batch_data, dict) and '_items' in batch_data:
            entities = batch_data['_items']
        elif isinstance(batch_data, list):
            entities = batch_data
        else:
            entities = [batch_data] if batch_data else []
        
        for entity_data in entities:
            fabric_manager.create_pointer(entity_data)
            
    except Exception as e:
        logger.error(f"❌ Fabricバッチフックエラー: {e}")

def fabric_hook_systemvthings(request, payload):
    """systemvthings処理時のFabricフック"""
    if fabric_manager is None:
        return
    
    try:
        batch_data = json.loads(payload.get_data().decode('utf-8'))
        
        if isinstance(batch_data, dict) and '_items' in batch_data:
            entities = batch_data['_items']
        else:
            entities = batch_data if isinstance(batch_data, list) else []
        
        for entity_data in entities:
            # 元のコードと同じようにIDを変換
            if 'id' in entity_data:
                entity_data["id"] = entity_data["id"].replace("/", ":")
            
            fabric_manager.create_pointer(entity_data)
            
    except Exception as e:
        logger.error(f"❌ FabricSystemvThingsフックエラー: {e}")

# ステータス確認用エンドポイント追加のための関数
def get_fabric_status():
    """Fabric統合機能のステータスを取得"""
    if fabric_manager is None:
        return {"error": "Fabric統合機能が初期化されていません"}
    
    return fabric_manager.get_status()

# シャットダウンハンドラー
import atexit

def shutdown_fabric_manager():
    """シャットダウン時の処理"""
    if fabric_manager:
        fabric_manager.shutdown()

atexit.register(shutdown_fabric_manager)

# 統合機能が正常に初期化された場合のみフック設定
if fabric_manager:
    # 既存のフック設定に追加
    app.on_post_POST_entitiesPOSTDELETEendpoint += fabric_hook_entity_creation
    app.on_post_POST_entitiesPOSTattrsendpoint += fabric_hook_entity_creation
    app.on_post_POST_batchentitiesUpdatePOSTendpoint += fabric_hook_batch_update
    app.on_post_GET_systemvthingsendpoint += fabric_hook_systemvthings
    
    logger.info("🎉 System vSilo with Enhanced Fabric Integration Ready!")
else:
    logger.warning("⚠️ Fabric統合機能なしでSystem vSiloが開始されました")

# ここまで

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=9090)