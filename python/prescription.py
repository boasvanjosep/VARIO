import math
EARTH_RADIUS_M=6371000.0

def haversine_m(lat1,lon1,lat2,lon2):
    p1,p2=math.radians(lat1),math.radians(lat2); dp=math.radians(lat2-lat1); dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*EARTH_RADIUS_M*math.asin(math.sqrt(a))

def _degrees(value):
    """Accept both ordinary degrees and the MAVLink degrees*1e7 format."""
    value = float(value)
    return value / 1e7 if abs(value) > 1000 else value

def nearest_point(df,lat,lon):
    query_lat, query_lon = _degrees(lat), _degrees(lon)
    distances=[haversine_m(query_lat, query_lon, _degrees(r.lat), _degrees(r.lon))
               for r in df.itertuples()]
    i=min(range(len(distances)),key=distances.__getitem__)
    return df.iloc[i],distances[i]
