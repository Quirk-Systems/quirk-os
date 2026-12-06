// QCOMP-001: candidate, synthetic-only, provider-independent. No I/O or execution authority.
export const INPUT_SCHEMA = {
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://quirk.dev/schemas/competence-selection-candidate.schema.json",
  "title": "Quirk competence selection candidate input",
  "description": "Synthetic-only local evaluation. Neither schema validity nor selection authorizes execution.",
  "type": "object",
  "properties": {
    "kind": {
      "const": "quirk.competence.snapshot.v0.1"
    },
    "mode": {
      "const": "synthetic_fixture"
    },
    "as_of": {
      "type": "integer",
      "minimum": 0,
      "maximum": 9007199254740991
    },
    "request": {
      "$ref": "#/$defs/request"
    },
    "providers": {
      "type": "array",
      "maxItems": 256,
      "items": {
        "$ref": "#/$defs/provider"
      }
    },
    "evidence": {
      "type": "array",
      "maxItems": 256,
      "items": {
        "$ref": "#/$defs/evidence"
      }
    }
  },
  "required": [
    "kind",
    "mode",
    "as_of",
    "request",
    "providers",
    "evidence"
  ],
  "additionalProperties": false,
  "$defs": {
    "metrics": {
      "type": "object",
      "properties": {
        "quality_low_bp": {
          "type": "integer",
          "minimum": 0,
          "maximum": 10000
        },
        "quality_high_bp": {
          "type": "integer",
          "minimum": 0,
          "maximum": 10000
        },
        "retained_low_bp": {
          "type": "integer",
          "minimum": 0,
          "maximum": 10000
        },
        "retained_high_bp": {
          "type": "integer",
          "minimum": 0,
          "maximum": 10000
        },
        "cost_microusd": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "human_seconds": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "latency_ms": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        }
      },
      "required": [
        "quality_low_bp",
        "quality_high_bp",
        "retained_low_bp",
        "retained_high_bp",
        "cost_microusd",
        "human_seconds",
        "latency_ms"
      ],
      "additionalProperties": false
    },
    "request": {
      "type": "object",
      "properties": {
        "id": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "capability": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "domain": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "profile": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "context": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "goal": {
          "enum": [
            "deliver",
            "develop"
          ]
        },
        "minimum_samples": {
          "type": "integer",
          "minimum": 1,
          "maximum": 1000000
        },
        "quality_min_bp": {
          "type": "integer",
          "minimum": 0,
          "maximum": 10000
        },
        "retained_min_bp": {
          "type": "integer",
          "minimum": 0,
          "maximum": 10000
        },
        "cost_max_microusd": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "human_seconds_max": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "latency_max_ms": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "reviewed_restrictions": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        }
      },
      "required": [
        "id",
        "capability",
        "domain",
        "profile",
        "context",
        "goal",
        "minimum_samples",
        "quality_min_bp",
        "retained_min_bp",
        "cost_max_microusd",
        "human_seconds_max",
        "latency_max_ms",
        "reviewed_restrictions"
      ],
      "additionalProperties": false
    },
    "provider": {
      "type": "object",
      "properties": {
        "id": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "revision": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "kind": {
          "enum": [
            "human_specialist",
            "ai_model",
            "deterministic_function",
            "mathematical_method",
            "workflow",
            "collective",
            "mechanical",
            "institutional",
            "environmental",
            "composite"
          ]
        },
        "capabilities": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        },
        "domains": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        },
        "source_ref": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "restrictions": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        },
        "uncertainties": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        }
      },
      "required": [
        "id",
        "revision",
        "kind",
        "capabilities",
        "domains",
        "source_ref",
        "restrictions",
        "uncertainties"
      ],
      "additionalProperties": false
    },
    "evidence": {
      "type": "object",
      "properties": {
        "id": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "provider_id": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "provider_revision": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "capability": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "domain": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "profile": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "context": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "goal": {
          "enum": [
            "deliver",
            "develop"
          ]
        },
        "observed_at": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "expires_at": {
          "type": "integer",
          "minimum": 0,
          "maximum": 9007199254740991
        },
        "samples": {
          "type": "integer",
          "minimum": 1,
          "maximum": 1000000
        },
        "source_ref": {
          "type": "string",
          "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
        },
        "restrictions": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        },
        "uncertainties": {
          "type": "array",
          "items": {
            "type": "string",
            "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,159}$"
          },
          "maxItems": 128,
          "uniqueItems": true
        },
        "metrics": {
          "$ref": "#/$defs/metrics"
        }
      },
      "required": [
        "id",
        "provider_id",
        "provider_revision",
        "capability",
        "domain",
        "profile",
        "context",
        "goal",
        "observed_at",
        "expires_at",
        "samples",
        "source_ref",
        "restrictions",
        "uncertainties",
        "metrics"
      ],
      "additionalProperties": false
    }
  }
};
function makeSelector(schema) {
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  const uniq=a=>[...new Set(a)].sort();
  const invalid=(code)=>({kind:"quirk.competence.selection.v0.1",status:"invalid",event:"competence.selection.invalid",reason:code,authority_effect:"none",execution:"not_attempted",recommended:null,candidates:[]});
  // Small validator for the exact, closed subset of JSON Schema used by this pack.
  function check(s,v,path="$") {
    if(s.$ref) return check(schema.$defs[s.$ref.split("/").pop()],v,path);
    if(own(s,"const")&&v!==s.const) return path+":const";
    if(s.enum&&!s.enum.includes(v)) return path+":enum";
    if(s.type==="string"&&(typeof v!=="string"||!new RegExp(s.pattern).test(v))) return path+":string";
    if(s.type==="integer"&&(!Number.isSafeInteger(v)||v<s.minimum||v>s.maximum)) return path+":integer";
    if(s.type==="object"){
      if(v===null||typeof v!=="object"||Array.isArray(v)||![Object.prototype,null].includes(Object.getPrototypeOf(v))) return path+":object";
      for(const k of s.required) if(!own(v,k)) return path+"."+k+":missing";
      for(const k of Object.keys(v)) if(!own(s.properties,k)) return path+":unknown_property";
      for(const k of s.required){const e=check(s.properties[k],v[k],path+"."+k);if(e)return e;}
    }
    if(s.type==="array"){
      if(!Array.isArray(v)||v.length>s.maxItems)return path+":array";
      if(s.uniqueItems&&new Set(v).size!==v.length)return path+":duplicates";
      for(let i=0;i<v.length;i++){const e=check(s.items,v[i],path+"["+i+"]");if(e)return e;}
    }
    return null;
  }
  function select(snapshot) {
    const shape=check(schema,snapshot); if(shape)return invalid("INVALID_SHAPE:"+shape);
    const {request:r,as_of:now,providers,evidence}=snapshot;
    if(r.goal==="deliver"&&r.retained_min_bp!==0)return invalid("RETENTION_THRESHOLD_REQUIRES_DEVELOP_GOAL");
    if(r.goal==="develop"&&r.retained_min_bp===0)return invalid("DEVELOP_GOAL_REQUIRES_RETENTION_THRESHOLD");
    if(new Set(providers.map(p=>p.id)).size!==providers.length)return invalid("DUPLICATE_PROVIDER_ID");
    if(new Set(evidence.map(e=>e.id)).size!==evidence.length)return invalid("DUPLICATE_EVIDENCE_ID");
    for(const e of evidence){
      const m=e.metrics;
      if(e.observed_at>=e.expires_at||m.quality_low_bp>m.quality_high_bp||m.retained_low_bp>m.retained_high_bp)return invalid("INCONSISTENT_EVIDENCE");
      if(!providers.some(p=>p.id===e.provider_id&&p.revision===e.provider_revision))return invalid("UNBOUND_PROVIDER_REVISION");
    }
    const candidates=providers.slice().sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0).map(p=>{
      const matching=evidence.filter(e=>e.provider_id===p.id&&e.provider_revision===p.revision&&e.capability===r.capability&&e.domain===r.domain&&e.profile===r.profile&&e.context===r.context&&e.goal===r.goal).sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0);
      const fresh=matching.filter(e=>e.observed_at<=now&&now<e.expires_at);
      const reasons=[];
      if(!p.capabilities.includes(r.capability)||!p.domains.includes(r.domain))reasons.push("NOT_APPLICABLE");
      if(!matching.length)reasons.push("NO_COMPARABLE_EVIDENCE");
      else if(!fresh.length)reasons.push("STALE_OR_FUTURE_EVIDENCE");
      else if(fresh.length!==1)reasons.push("AMBIGUOUS_EVIDENCE");
      const restrictions=uniq([...p.restrictions,...matching.flatMap(e=>e.restrictions)]);
      const uncertainties=uniq([...p.uncertainties,...matching.flatMap(e=>e.uncertainties)]);
      if(restrictions.some(x=>!r.reviewed_restrictions.includes(x)))reasons.push("RESTRICTION_REVIEW_REQUIRED");
      if(fresh.length===1){
        const e=fresh[0],m=e.metrics;
        if(e.samples<r.minimum_samples)reasons.push("INSUFFICIENT_SAMPLES");
        if(m.quality_low_bp<r.quality_min_bp)reasons.push("QUALITY_FLOOR");
        if(r.goal==="develop"&&m.retained_low_bp<r.retained_min_bp)reasons.push("RETAINED_CAPABILITY_FLOOR");
        if(m.cost_microusd>r.cost_max_microusd)reasons.push("COST_CEILING");
        if(m.human_seconds>r.human_seconds_max)reasons.push("HUMAN_EFFORT_CEILING");
        if(m.latency_ms>r.latency_max_ms)reasons.push("LATENCY_CEILING");
      }
      return {provider:p,evidence:matching,restrictions,uncertainties,eligible:reasons.length===0,reasons,metrics:fresh.length===1?fresh[0].metrics:null};
    });
    // Conservative dominance: use quality/retention lower bounds, no hidden weights.
    // In development, practice time is a hard constraint, not a quantity to minimize.
    function dimensions(c){const m=c.metrics;return r.goal==="develop"?[m.quality_low_bp,m.retained_low_bp,-m.cost_microusd,-m.latency_ms]:[m.quality_low_bp,-m.cost_microusd,-m.human_seconds,-m.latency_ms];}
    function dominates(a,b){const x=dimensions(a),y=dimensions(b);return x.every((v,i)=>v>=y[i])&&x.some((v,i)=>v>y[i]);}
    const eligible=candidates.filter(c=>c.eligible);
    const frontier=eligible.filter(c=>!eligible.some(other=>other!==c&&dominates(other,c)));
    const recommended=frontier.length===1?{provider_id:frontier[0].provider.id,revision:frontier[0].provider.revision,evidence_id:frontier[0].evidence.find(e=>e.observed_at<=now&&now<e.expires_at).id}:null;
    const status=recommended?"proposed":"held";
    // Copy output so subsequent caller mutations cannot rewrite this in-memory receipt.
    return JSON.parse(JSON.stringify({kind:"quirk.competence.selection.v0.1",mode:snapshot.mode,as_of:now,request:r,status,event:"competence.selection."+status,reason:recommended?"UNIQUE_NONDOMINATED_CANDIDATE":frontier.length?"TRADEOFF_OR_TIE":"NO_ELIGIBLE_CANDIDATE",authority_effect:"none",execution:"not_attempted",recommended,frontier:frontier.map(c=>c.provider.id),candidates}));
  }
  return {select,checkInput:s=>check(schema,s)};
}
export const {select: selectFromSyntheticSnapshot, checkInput} = makeSelector(INPUT_SCHEMA);
