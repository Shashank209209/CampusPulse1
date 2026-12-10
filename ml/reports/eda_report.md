# Synthetic campus EDA
Two non-contiguous periods with different simulator configurations. Device breakdown absent for 2025.
## Dimensions
```
(432000, 86)
```
## Data types
```
timestamp                     datetime64[us, Asia/Kolkata]
room_id                                                str
building_id                                            str
room_type                                              str
room_capacity                                        int64
area_sqft                                            int64
num_ac                                               int64
num_fans                                             int64
num_lights                                           int64
num_computers                                        int64
num_projectors                                       int64
ac_power_watts                                     float64
fan_power_watts                                    float64
light_power_watts                                  float64
computer_power_watts                               float64
projector_power_watts                              float64
standby_power_watts                                float64
installed_power_kw                                 float64
thermal_capacity_kwh_per_c                         float64
heat_transfer_kw_per_c                             float64
ac_cop                                             float64
comfort_min_temperature_c                          float64
comfort_max_temperature_c                          float64
hour                                                 int64
minute                                               int64
day_of_week                                          int64
is_weekend                                           int64
is_holiday                                           int64
class_scheduled                                      int64
expected_occupancy                                   int64
actual_occupancy                                     int64
minutes_to_next_class                                int64
minutes_since_last_class                           float64
is_unscheduled_usage                                 int64
outdoor_temperature_c                              float64
relative_humidity_percent                          float64
indoor_temperature_start_c                         float64
indoor_temperature_end_c                           float64
ac_units_on                                        float64
fans_on                                            float64
lights_on                                          float64
computers_on                                       float64
projectors_on                                      float64
ac_runtime_minutes                                 float64
fan_runtime_minutes                                float64
light_runtime_minutes                              float64
computer_runtime_minutes                           float64
projector_runtime_minutes                          float64
ac_energy_kwh                                      float64
fan_energy_kwh                                     float64
lighting_energy_kwh                                float64
computer_energy_kwh                                float64
projector_energy_kwh                               float64
standby_energy_kwh                                 float64
normal_energy_kwh                                  float64
observed_energy_kwh                                float64
excess_energy_kwh                                  float64
avoidable_energy_kwh                               float64
is_anomaly                                           int64
anomaly_type                                           str
anomaly_event_id                                       str
is_synthetic                                         int64
weather_source                                         str
capacity                                             int64
occupancy                                            int64
essential_load_kw                                  float64
outdoor_temperature                                float64
humidity                                           float64
indoor_temperature                                 float64
ac_runtime_hours                                   float64
computer_runtime_hours                             float64
device                                                 str
data_kind                                              str
campus_id                                              str
source_dataset                                         str
source_schema_version                                  str
configuration_version                                  str
source_building_id                                     str
source_room_id                                         str
source_room_type                                       str
source_anomaly_type                                    str
weather_source_raw                                     str
weather_alignment_method                               str
has_detailed_device_data                             int64
measurement_granularity                                str
indoor_temperature_c                               float64
```
## Missing values
```
timestamp                          0
room_id                            0
building_id                        0
room_type                          0
room_capacity                      0
area_sqft                          0
num_ac                             0
num_fans                           0
num_lights                         0
num_computers                      0
num_projectors                     0
ac_power_watts                216000
fan_power_watts               216000
light_power_watts             216000
computer_power_watts          216000
projector_power_watts         216000
standby_power_watts           216000
installed_power_kw                 0
thermal_capacity_kwh_per_c    216000
heat_transfer_kw_per_c        216000
ac_cop                        216000
comfort_min_temperature_c     216000
comfort_max_temperature_c     216000
hour                               0
minute                             0
day_of_week                        0
is_weekend                         0
is_holiday                         0
class_scheduled                    0
expected_occupancy                 0
actual_occupancy                   0
minutes_to_next_class              0
minutes_since_last_class      216000
is_unscheduled_usage               0
outdoor_temperature_c              0
relative_humidity_percent          0
indoor_temperature_start_c    216000
indoor_temperature_end_c      216000
ac_units_on                   216000
fans_on                       216000
lights_on                     216000
computers_on                  216000
projectors_on                 216000
ac_runtime_minutes                 0
fan_runtime_minutes           216000
light_runtime_minutes         216000
computer_runtime_minutes           0
projector_runtime_minutes     216000
ac_energy_kwh                 216000
fan_energy_kwh                216000
lighting_energy_kwh           216000
computer_energy_kwh           216000
projector_energy_kwh          216000
standby_energy_kwh            216000
normal_energy_kwh                  0
observed_energy_kwh                0
excess_energy_kwh                  0
avoidable_energy_kwh             210
is_anomaly                         0
anomaly_type                       0
anomaly_event_id              216000
is_synthetic                       0
weather_source                     0
capacity                           0
occupancy                          0
essential_load_kw             216000
outdoor_temperature                0
humidity                           0
indoor_temperature            216000
ac_runtime_hours                   0
computer_runtime_hours             0
device                        216000
data_kind                          0
campus_id                          0
source_dataset                     0
source_schema_version              0
configuration_version              0
source_building_id                 0
source_room_id                     0
source_room_type                   0
source_anomaly_type                0
weather_source_raw                 0
weather_alignment_method           0
has_detailed_device_data           0
measurement_granularity            0
indoor_temperature_c               0
```
## Energy distribution
```
       normal_energy_kwh  observed_energy_kwh
count      432000.000000        432000.000000
mean            0.288662             0.356120
std             0.672639             0.876354
min             0.007500             0.007500
25%             0.020500             0.021000
50%             0.074200             0.083000
75%             0.193600             0.204100
max             8.875640            10.212500
```
## Consumption by room type
```
              normal_energy_kwh  observed_energy_kwh
room_type                                           
classroom          47343.639293         54135.834669
laboratory         64148.007462         82996.187462
seminar_hall       13210.192379         16711.860268
```
## Building totals
```
building_id
B01    53738.935684
B02    52781.745360
B03    47323.201355
```
## Hourly mean
```
hour
0     0.122759
1     0.148467
2     0.162679
3     0.166227
4     0.158779
5     0.165656
6     0.169025
7     0.162276
8     0.259954
9     0.724305
10    0.699421
11    0.851521
12    0.600298
13    0.803369
14    0.770921
15    0.931974
16    0.479792
17    0.246034
18    0.152097
19    0.159174
20    0.167861
21    0.164134
22    0.149785
23    0.130374
```
## Daily totals
```
timestamp
2025-01-01    1033.312400
2025-01-02    1020.646900
2025-01-03     933.506700
2025-01-04     332.876900
2025-01-05     327.350300
2025-01-06    1011.287000
2025-01-07    1055.966700
2025-01-08    1126.270800
2025-01-09     990.244600
2025-01-10    1042.616100
2025-01-11     336.233000
2025-01-12     330.468900
2025-01-13    1205.357100
2025-01-14    1058.140500
2025-01-15     778.849400
2025-01-16    1038.249500
2025-01-17    1023.960300
2025-01-18     368.471300
2025-01-19     337.383600
2025-01-20    1045.188300
2025-01-21    1149.534600
2025-01-22    1144.305700
2025-01-23    1214.943700
2025-01-24    1043.627700
2025-01-25     362.715500
2025-01-26     358.715300
2025-01-27    1159.350500
2025-01-28    1143.286000
2025-01-29    1123.126300
2025-01-30    1139.095800
2025-01-31    1215.627500
2025-02-01     351.019200
2025-02-02     358.757600
2025-02-03    1187.817300
2025-02-04    1202.972400
2025-02-05    1235.880500
2025-02-06    1221.472100
2025-02-07    1221.937600
2025-02-08     345.735200
2025-02-09     354.893900
2025-02-10    1122.084500
2025-02-11    1216.057500
2025-02-12    1199.318900
2025-02-13    1276.869800
2025-02-14    1279.371400
2025-02-15     360.114400
2025-02-16     360.366100
2025-02-17    1206.726300
2025-02-18    1284.915600
2025-02-19    1271.846700
2025-02-20    1271.319600
2025-02-21    1267.676500
2025-02-22     364.147100
2025-02-23     331.179800
2025-02-24    1292.191600
2025-02-25    1221.138500
2025-02-26    1269.377100
2025-02-27    1208.241900
2025-02-28    1265.087500
2025-03-01     339.988700
2025-03-02     337.138000
2025-03-03    1291.621100
2025-03-04    1343.826000
2025-03-05    1332.875900
2025-03-06    1339.284700
2025-03-07    1254.879100
2025-03-08     358.352000
2025-03-09     360.565300
2025-03-10    1204.889900
2025-03-11    1260.765200
2025-03-12    1275.174700
2025-03-13    1291.346200
2025-03-14    1369.028200
2025-03-15     345.471300
2025-03-16     374.412200
2025-03-17    1338.613300
2025-03-18    1341.075400
2025-03-19    1276.020900
2025-03-20    1276.517000
2025-03-21    1281.024800
2025-03-22     353.098000
2025-03-23     346.962000
2025-03-24    1277.482500
2025-03-25    1284.338900
2025-03-26    1363.297500
2025-03-27    1347.710800
2025-03-28    1365.731000
2025-03-29     353.673600
2025-03-30     360.564200
2025-03-31    1347.359800
2026-09-03     637.925106
2026-09-04     805.252118
2026-09-05    1164.331877
2026-09-06     611.010500
2026-09-07     878.594780
2026-09-08     870.736194
2026-09-09     929.048781
2026-09-10     769.420062
2026-09-11     661.967472
2026-09-12     968.559022
2026-09-13     683.268000
2026-09-14     823.389705
2026-09-15     800.295689
2026-09-16     784.439056
2026-09-17     978.605630
2026-09-18     830.310800
2026-09-19    1039.003637
2026-09-20     794.610500
2026-09-21     708.878933
2026-09-22     692.718730
2026-09-23     722.311497
2026-09-24     634.262834
2026-09-25     822.541046
2026-09-26     844.964798
2026-09-27     836.608500
2026-09-28     746.228181
2026-09-29     573.872152
2026-09-30     764.570638
2026-10-01     590.782990
2026-10-02     808.989500
2026-10-03     843.842912
2026-10-04     656.582500
2026-10-05     820.239279
2026-10-06     717.167907
2026-10-07     739.974816
2026-10-08     733.382483
2026-10-09     762.369339
2026-10-10     901.260903
2026-10-11     660.849500
2026-10-12     769.571325
2026-10-13     862.280893
2026-10-14     892.624053
2026-10-15     847.950242
2026-10-16     690.491024
2026-10-17     862.003578
2026-10-18     866.847000
2026-10-19     620.998559
2026-10-20     693.582853
2026-10-21     739.448707
2026-10-22     678.391568
2026-10-23     704.322961
2026-10-24     872.366260
2026-10-25     669.157000
2026-10-26     586.562518
2026-10-27     618.598699
2026-10-28     664.893754
2026-10-29     600.648520
2026-10-30     680.079033
2026-10-31     947.693513
2026-11-01     709.872500
2026-11-02     696.804871
2026-11-03     648.012082
2026-11-04     763.125728
2026-11-05     740.457140
2026-11-06     686.400530
2026-11-07     646.606559
2026-11-08     803.210000
2026-11-09     644.058000
2026-11-10     609.227117
2026-11-11     758.933906
2026-11-12     682.018830
2026-11-13     774.657367
2026-11-14     932.655477
2026-11-15     386.917000
2026-11-16     688.801418
2026-11-17     758.657571
2026-11-18     670.478674
2026-11-19     855.802291
2026-11-20     610.834143
2026-11-21     894.223708
2026-11-22     736.264500
2026-11-23     737.642140
2026-11-24     760.985568
2026-11-25     700.714747
2026-11-26     631.219337
2026-11-27     723.765524
2026-11-28     979.042225
2026-11-29     783.253500
2026-11-30     741.894587
2026-12-01     613.351228
```
## Weekly totals
```
timestamp
2025-01    3647.693200
2025-02    5893.087100
2025-03    5810.411700
2025-04    6319.030800
2025-05    6490.262900
2025-06    6770.709000
2025-07    6814.182600
2025-08    6997.811600
2025-09    6933.163300
2025-10    7281.404100
2025-11    7121.087700
2025-12    7213.311400
2025-13    7352.798500
2025-14    1347.359800
2026-36    3218.519601
2026-37    5761.594310
2026-38    6050.655016
2026-39    5262.286339
2026-40    4984.868873
2026-41    5335.244228
2026-42    5791.768116
2026-43    4978.267909
2026-44    4808.348537
2026-45    4984.616910
2026-46    4788.467697
2026-47    5215.062305
2026-48    5316.623042
2026-49    1355.245815
```
## Weekend and holiday
```
is_weekend  is_holiday
0           0             0.404052
            1             0.302718
1           0             0.240979
            1             0.295780
```
## Anomaly categories
```
anomaly_type
NORMAL                      413584
WEEKEND_WASTE                 5770
MULTIPLE_EQUIPMENT_WASTE      2524
LIGHTS_LEFT_ON                2363
PROJECTOR_LEFT_ON             2346
FANS_LEFT_ON                  2307
OVERNIGHT_COMPUTERS            917
AC_LEFT_ON                     878
HOLIDAY_WASTE                  620
UNUSUAL_CONSUMPTION            306
UNUSUAL_READING                210
EXCESSIVE_AC_USAGE             175
```
## Normal vs abnormal
```
               count      mean       std     min     25%     50%     75%       max
is_anomaly                                                                        
0           413584.0  0.295717  0.679425  0.0075  0.0205  0.0779  0.1963   8.64265
1            18416.0  1.712642  2.393070  0.0585  0.1775  0.4930  1.9930  10.21250
```
## Indoor temperature
```
count    432000.000000
mean         24.040402
std           2.556661
min           8.021934
25%          22.212388
50%          24.126695
75%          25.727060
max          33.650000
```
## Equipment energy (detailed source only)
```
ac_energy_kwh           22347.545321
fan_energy_kwh           4304.827114
lighting_energy_kwh      3175.215812
computer_energy_kwh     29676.091160
projector_energy_kwh     4563.569293
standby_energy_kwh       3784.320000
```
## Potential excess by room (simulated, not guaranteed savings)
```
room_id
R001     406.098880
R002     563.873889
R003     145.647781
R004     124.028532
R005     334.295553
R006     153.488149
R007     336.509828
R008     146.723058
R009     157.204020
R010     491.892963
R011     136.092057
R012     374.494666
R013     292.092800
R014     344.869747
R015     159.730783
R016     130.717950
R017     243.848550
R018     134.747135
R019     149.534836
R020     357.279706
R021     451.620777
R022     248.286738
R023     120.567657
R024     424.100990
R025     285.598623
R026     121.857247
R027     157.191841
R028     106.940420
R029     133.680316
R030     150.053077
R031    1499.516291
R032    1427.256445
R033     895.760932
R034    1161.099596
R035    1717.296093
R036    1629.896634
R037    1500.311420
R038    1366.920964
R039    1107.632668
R040    1167.057483
R041    1403.114783
R042     547.413986
R043    2225.131693
R044    1496.023188
R045    2233.561993
R046     833.798806
R047     458.528740
R048     873.669742
R049     791.668393
R050     737.185787
```
## Correlations
```
                           outdoor_temperature_c  relative_humidity_percent  actual_occupancy  indoor_temperature_c  observed_energy_kwh
outdoor_temperature_c                   1.000000                  -0.816064          0.293364              0.613683             0.239755
relative_humidity_percent              -0.816064                   1.000000         -0.244421             -0.431282            -0.207052
actual_occupancy                        0.293364                  -0.244421          1.000000              0.010323             0.442575
indoor_temperature_c                    0.613683                  -0.431282          0.010323              1.000000            -0.015104
observed_energy_kwh                     0.239755                  -0.207052          0.442575             -0.015104             1.000000
```