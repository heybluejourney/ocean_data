-- =============================================================
-- database/schema.sql : ocean_data 테이블 정의 (자동 생성 파일)
-- - backend/app/models/ 의 모델에서 core/init_db.py 가 만든 SQL입니다.
-- - 직접 고치지 말고 모델을 고친 뒤 다시 생성합니다.
-- - 생성 시각: 2026-12-16 15:01
-- =============================================================

CREATE TABLE coast_point (
	point_id VARCHAR(30) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	city VARCHAR(10) NOT NULL, 
	source VARCHAR(10) NOT NULL, 
	source_code VARCHAR(10), 
	latitude NUMERIC(9, 6) NOT NULL, 
	longitude NUMERIC(9, 6) NOT NULL, 
	tide_lat NUMERIC(9, 6), 
	tide_lon NUMERIC(9, 6), 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (point_id)
);

CREATE TABLE collect_log (
	api_name VARCHAR(50) NOT NULL, 
	last_attempt_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	last_status VARCHAR(10) NOT NULL, 
	last_success_at TIMESTAMP WITH TIME ZONE, 
	last_row_count INTEGER, 
	last_error TEXT, 
	PRIMARY KEY (api_name), 
	CONSTRAINT ck_collect_log_status CHECK (last_status IN ('success', 'fail'))
);

CREATE TABLE jeju_cctv (
	cctv_code VARCHAR(10) NOT NULL, 
	spot_name VARCHAR(100) NOT NULL, 
	spot_type VARCHAR(10), 
	latitude NUMERIC(9, 6), 
	longitude NUMERIC(9, 6), 
	stream_url VARCHAR(300), 
	is_active BOOLEAN NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (cctv_code)
);

CREATE TABLE lunar_calendar (
	sol_date DATE NOT NULL, 
	sol_week VARCHAR(2), 
	lun_year INTEGER NOT NULL, 
	lun_month INTEGER NOT NULL, 
	lun_day INTEGER NOT NULL, 
	is_leap_month BOOLEAN NOT NULL, 
	lun_month_days INTEGER, 
	lun_secha VARCHAR(20), 
	lun_wolgeon VARCHAR(20), 
	lun_iljin VARCHAR(20), 
	sol_jd INTEGER, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (sol_date)
);

CREATE TABLE mid_sea_forecast (
	reg_id VARCHAR(10) NOT NULL, 
	forecast_date DATE NOT NULL, 
	period VARCHAR(3) NOT NULL, 
	reg_name VARCHAR(30) NOT NULL, 
	days_after INTEGER NOT NULL, 
	weather VARCHAR(30), 
	wave_min FLOAT, 
	wave_max FLOAT, 
	issued_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (reg_id, forecast_date, period)
);

CREATE TABLE mid_temperature (
	reg_id VARCHAR(10) NOT NULL, 
	forecast_date DATE NOT NULL, 
	reg_name VARCHAR(30) NOT NULL, 
	days_after INTEGER NOT NULL, 
	ta_min FLOAT, 
	ta_min_low FLOAT, 
	ta_min_high FLOAT, 
	ta_max FLOAT, 
	ta_max_low FLOAT, 
	ta_max_high FLOAT, 
	issued_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (reg_id, forecast_date)
);

CREATE TABLE roms_forecast (
	predicted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	latitude NUMERIC(9, 6) NOT NULL, 
	longitude NUMERIC(9, 6) NOT NULL, 
	water_temp FLOAT, 
	current_dir FLOAT, 
	current_speed FLOAT, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (predicted_at, latitude, longitude)
);

CREATE TABLE short_forecast (
	nx INTEGER NOT NULL, 
	ny INTEGER NOT NULL, 
	forecast_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	category VARCHAR(10) NOT NULL, 
	area_name VARCHAR(20) NOT NULL, 
	fcst_value VARCHAR(20) NOT NULL, 
	value_num FLOAT, 
	base_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (nx, ny, forecast_at, category)
);

CREATE TABLE sun_moon (
	location VARCHAR(20) NOT NULL, 
	loc_date DATE NOT NULL, 
	latitude NUMERIC(9, 6), 
	longitude NUMERIC(9, 6), 
	sunrise TIME WITHOUT TIME ZONE, 
	sun_transit TIME WITHOUT TIME ZONE, 
	sunset TIME WITHOUT TIME ZONE, 
	moonrise TIME WITHOUT TIME ZONE, 
	moon_transit TIME WITHOUT TIME ZONE, 
	moonset TIME WITHOUT TIME ZONE, 
	civil_dawn TIME WITHOUT TIME ZONE, 
	civil_dusk TIME WITHOUT TIME ZONE, 
	nautical_dawn TIME WITHOUT TIME ZONE, 
	nautical_dusk TIME WITHOUT TIME ZONE, 
	astro_dawn TIME WITHOUT TIME ZONE, 
	astro_dusk TIME WITHOUT TIME ZONE, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (location, loc_date)
);

CREATE TABLE tide_forecast (
	obs_code VARCHAR(10) NOT NULL, 
	predicted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	obs_name VARCHAR(50) NOT NULL, 
	latitude NUMERIC(9, 6), 
	longitude NUMERIC(9, 6), 
	tide_level FLOAT, 
	extreme_code VARCHAR(5), 
	is_high_tide BOOLEAN, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (obs_code, predicted_at)
);

CREATE TABLE tide_observation (
	obs_code VARCHAR(10) NOT NULL, 
	observed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	obs_name VARCHAR(50) NOT NULL, 
	latitude NUMERIC(9, 6), 
	longitude NUMERIC(9, 6), 
	water_temp FLOAT, 
	air_temp FLOAT, 
	air_pressure FLOAT, 
	wind_dir FLOAT, 
	wind_speed FLOAT, 
	wind_gust FLOAT, 
	tide_level FLOAT, 
	salinity FLOAT, 
	current_dir FLOAT, 
	current_speed FLOAT, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (obs_code, observed_at)
);

CREATE TABLE tidebed_prediction (
	point_id VARCHAR(30) NOT NULL, 
	predicted_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	point_name VARCHAR(100) NOT NULL, 
	latitude NUMERIC(9, 6) NOT NULL, 
	longitude NUMERIC(9, 6) NOT NULL, 
	tide_level FLOAT, 
	ref_station VARCHAR(50), 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (point_id, predicted_at)
);

CREATE TABLE typhoon_info (
	id SERIAL NOT NULL, 
	typ_seq INTEGER, 
	issued_at TIMESTAMP WITH TIME ZONE, 
	typ_name VARCHAR(50), 
	latitude FLOAT, 
	longitude FLOAT, 
	location VARCHAR(100), 
	raw JSONB NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE weather_warning (
	stn_id VARCHAR(5) NOT NULL, 
	issued_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	tm_seq INTEGER NOT NULL, 
	title VARCHAR(200) NOT NULL, 
	collected_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (stn_id, issued_at, tm_seq)
);
