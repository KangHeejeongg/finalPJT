-- ================================================================
-- 손편지 AI — 수어 에셋 DB 스키마
-- PoC-A2: 1,000단어 인덱싱, p95 검색 < 30ms 목표
-- ================================================================

-- 클립 메타데이터
CREATE TABLE IF NOT EXISTS sign_clips (
    clip_id           VARCHAR(64)  PRIMARY KEY,
    gloss_label       VARCHAR(128) NOT NULL,
    source            VARCHAR(32)  NOT NULL,      -- 'aihub_word' | 'aihub_sentence'
    duration_ms       INTEGER      NOT NULL,
    frame_count       INTEGER      NOT NULL,
    signer_id         VARCHAR(32),
    split             VARCHAR(8)   NOT NULL DEFAULT 'train',  -- 'train' | 'val' | 'test'
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sign_clips_gloss
    ON sign_clips (gloss_label);

CREATE INDEX IF NOT EXISTS idx_sign_clips_split
    ON sign_clips (split, gloss_label);


-- 키포인트 데이터 (JSONB)
-- 접근 패턴: clip_id 로 전체 프레임 조회 → 관절별 인덱스 불필요
CREATE TABLE IF NOT EXISTS keypoint_sequences (
    seq_id            BIGSERIAL    PRIMARY KEY,
    clip_id           VARCHAR(64)  NOT NULL REFERENCES sign_clips (clip_id) ON DELETE CASCADE,
    frames            JSONB        NOT NULL,      -- [{ts_ms, pose, lh, rh, face}]
    frame_count       INTEGER      NOT NULL,
    keypoint_version  VARCHAR(16)  NOT NULL DEFAULT 'aihub_v1',
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_kp_seq_clip
    ON keypoint_sequences (clip_id);


-- 글로스 어휘 (검색 메타데이터)
CREATE TABLE IF NOT EXISTS sign_glosses (
    gloss             VARCHAR(128) PRIMARY KEY,
    category          VARCHAR(64),               -- 의미 카테고리 (인사/숫자/가족 등)
    clip_count        INTEGER      NOT NULL DEFAULT 0,
    canonical_clip_id VARCHAR(64)  REFERENCES sign_clips (clip_id) ON DELETE SET NULL,
    aliases           TEXT[]       NOT NULL DEFAULT '{}'::TEXT[],
    updated_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 별칭(방언/변형 표기) 검색용 GIN 인덱스
CREATE INDEX IF NOT EXISTS idx_gloss_aliases
    ON sign_glosses USING gin (aliases);

CREATE INDEX IF NOT EXISTS idx_gloss_category
    ON sign_glosses (category);


-- AI Hub 형태소/비수지 라벨
-- 어순 변환 평가 데이터 추출에 사용
CREATE TABLE IF NOT EXISTS morpheme_labels (
    label_id          BIGSERIAL    PRIMARY KEY,
    clip_id           VARCHAR(64)  NOT NULL REFERENCES sign_clips (clip_id) ON DELETE CASCADE,
    start_ms          INTEGER      NOT NULL,
    end_ms            INTEGER      NOT NULL,
    morpheme          VARCHAR(128) NOT NULL,
    grammar_attr      JSONB        NOT NULL DEFAULT '{}'::JSONB,
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_morpheme_clip
    ON morpheme_labels (clip_id);


-- 어순 변환 평가 쌍
-- AI Hub 형태소 라벨 및 수동 레이블링 데이터에서 추출
CREATE TABLE IF NOT EXISTS ordering_eval_pairs (
    pair_id           BIGSERIAL    PRIMARY KEY,
    korean_text       TEXT         NOT NULL,
    ksl_gloss_order   TEXT[]       NOT NULL,      -- 정답 글로스 어순
    source            VARCHAR(32)  NOT NULL DEFAULT 'aihub',  -- 'aihub' | 'manual'
    difficulty        SMALLINT     NOT NULL DEFAULT 1,        -- 1=단순 2=복합 3=관용
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT now()
);
