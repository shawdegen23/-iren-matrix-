-- I-REN Matrix: agency list from the team Drive (deduplicated).
-- Utilities are best-known starting points, NOT verified. They get confirmed per building
-- against the CEC service-territory maps.
insert into public.agencies
  (name, agency_type, county, electric_utilities, gas_utilities, utility_note, is_pilot, notes)
values
-- Counties
('Riverside County','county','Riverside','{SCE,RPU,IID,MVU}','{SoCalGas,Southwest Gas}','County spans several territories; per-building check essential',true,null),
('San Bernardino County','county','San Bernardino','{SCE,Bear Valley Electric,MVUS,RCMU}','{SoCalGas,Southwest Gas}','County spans several territories; per-building check essential',true,'Drive folder: "San Bernardino, County"'),

-- Cities: Riverside County
('Riverside (City)','city','Riverside','{RPU}','{SoCalGas}','Riverside Public Utilities electric: gas-only for I-REN',false,'Drive folder: "Riverside, City"'),
('Banning','city','Riverside','{Banning Electric}','{SoCalGas}','City-owned electric: gas-only',false,null),
('Beaumont','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Blythe','city','Riverside','{SCE}','{Southwest Gas}','Gas provider to verify',false,null),
('Calimesa','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Canyon Lake','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Cathedral City','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Coachella','city','Riverside','{IID}','{SoCalGas}','IID electric: gas-only',false,null),
('Corona','city','Riverside','{SCE,Corona DWP}','{SoCalGas}','Corona DWP serves some newer areas',false,null),
('Desert Hot Springs','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Eastvale','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Hemet','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Indian Wells','city','Riverside','{IID}','{SoCalGas}','Likely IID electric: verify',false,null),
('Indio','city','Riverside','{IID}','{SoCalGas}','IID electric: gas-only',false,null),
('Jurupa Valley','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('La Quinta','city','Riverside','{IID}','{SoCalGas}','IID electric: gas-only',false,null),
('Lake Elsinore','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Menifee','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Moreno Valley','city','Riverside','{SCE,MVU}','{SoCalGas}','Moreno Valley Utility serves newer areas: per-building check',false,null),
('Murrieta','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Norco','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Palm Desert','city','Riverside','{SCE,IID}','{SoCalGas}','Split SCE/IID: per-building check',false,null),
('Palm Springs','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Perris','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Rancho Mirage','city','Riverside','{SCE,IID}','{SoCalGas}','Split SCE/IID: per-building check',false,null),
('San Jacinto','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Temecula','city','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Wildomar','city','Riverside','{SCE}','{SoCalGas}',null,false,null),

-- Cities: San Bernardino County
('Adelanto','city','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,null),
('Apple Valley','city','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,'Town of Apple Valley'),
('Barstow','city','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,null),
('Big Bear Lake','city','San Bernardino','{Bear Valley Electric}','{Southwest Gas}','Possibly neither fuel eligible: verify',false,null),
('Chino','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Chino Hills','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Colton','city','San Bernardino','{Colton Electric}','{SoCalGas}','City-owned electric: gas-only',false,null),
('Fontana','city','San Bernardino','{SCE}','{SoCalGas}',null,true,null),
('Grand Terrace','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Hesperia','city','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,null),
('Highland','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Montclair','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Ontario','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Rancho Cucamonga','city','San Bernardino','{SCE,RCMU}','{SoCalGas}','RCMU serves some areas: per-building check',false,null),
('Redlands','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Rialto','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('San Bernardino (City)','city','San Bernardino','{SCE}','{SoCalGas}',null,false,'Drive folder: "San Bernardino, City"'),
('Twentynine Palms','city','San Bernardino','{SCE}','{}','Gas service to verify (propane common)',false,null),
('Upland','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Victorville','city','San Bernardino','{SCE,MVUS}','{Southwest Gas}','High Desert: likely electric-only; city utility serves some areas',false,null),
('Yucaipa','city','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Yucca Valley','city','San Bernardino','{SCE}','{}','Gas service to verify (propane common)',false,'Town of Yucca Valley'),

-- K-12
('Apple Valley USD','k12','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,null),
('Beaumont USD','k12','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Colton Joint USD','k12','San Bernardino','{SCE,Colton Electric}','{SoCalGas}','Mixed: per-site check',false,null),
('Corona-Norco USD','k12','Riverside','{SCE,Corona DWP}','{SoCalGas}',null,true,null),
('Desert Sands USD','k12','Riverside','{IID,SCE}','{SoCalGas}','Mostly IID: gas-only at most sites',false,'Merged duplicate "Desert Sands" folder'),
('Hemet USD','k12','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Menifee Union SD','k12','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Moreno Valley USD','k12','Riverside','{SCE,MVU}','{SoCalGas}','Mixed: per-site check',false,null),
('Murrieta Valley USD','k12','Riverside','{SCE}','{SoCalGas}',null,true,null),
('Provisional Accelerated Learning Academy','k12','San Bernardino','{SCE}','{SoCalGas}',null,false,'Charter school'),
('San Bernardino County USD (name to confirm)','k12','San Bernardino','{SCE}','{SoCalGas}',null,false,'Folder says "San Bernadino County Unified School District": confirm if SB City USD or County Superintendent of Schools'),
('Temecula Valley USD','k12','Riverside','{SCE}','{SoCalGas}',null,true,null),
('Upland USD','k12','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Yucaipa-Calimesa Joint USD','k12','San Bernardino','{SCE}','{SoCalGas}',null,false,null),

-- Colleges & universities
('Barstow Community College District','college','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,null),
('College of the Desert','college','Riverside','{SCE,IID}','{SoCalGas}','Campuses in both SCE and IID areas',false,null),
('CSU San Bernardino','college','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Mt. San Jacinto Community College District','college','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Riverside Community College District','college','Riverside','{RPU,SCE,MVU}','{SoCalGas}','Riverside campus on RPU; Norco and Moreno Valley campuses per-site',true,null),
('San Bernardino Community College District','college','San Bernardino','{SCE}','{SoCalGas}',null,false,null),

-- Water
('Beaumont Cherry Valley Water District','water','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Cucamonga Valley Water District','water','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Eastern Municipal Water District','water','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Elsinore Valley Municipal Water District','water','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Idyllwild Water District','water','Riverside','{SCE}','{}','No piped gas likely: electric-only',false,null),
('Jurupa Community Services District','water','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Lucerne Valley Mutual Water Co.','water','San Bernardino','{SCE}','{}','Mutual water company: confirm program eligibility',false,null),
('Mission Springs Water District','water','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Monte Vista Water District','water','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('San Bernardino Municipal Water Department','water','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('Twentynine Palms Water District','water','San Bernardino','{SCE}','{}','Gas service to verify',false,null),
('Western Municipal Water District','water','Riverside','{SCE}','{SoCalGas}',null,false,'Merged duplicate folder'),

-- Other special districts
('Apple Valley Fire Protection District','special_district','San Bernardino','{SCE}','{Southwest Gas}','High Desert: likely electric-only',false,'AVFPD'),
('Beaumont Library District','special_district','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Housing Authority of the County of San Bernardino','special_district','San Bernardino','{SCE}','{SoCalGas,Southwest Gas}','Scattered sites: per-site check',false,null),
('Jurupa Area Recreation & Parks District','special_district','Riverside','{SCE}','{SoCalGas}',null,true,'Sports field lighting test case'),
('Northwest Mosquito & Vector Control District','special_district','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Ontario International Airport Authority','special_district','San Bernardino','{SCE}','{SoCalGas}',null,false,'OIAA'),
('San Bernardino County Fire Protection District','special_district','San Bernardino','{SCE,Bear Valley Electric}','{SoCalGas,Southwest Gas}','Stations across the county: per-site check',false,null),
('San Bernardino International Airport Authority','special_district','San Bernardino','{SCE}','{SoCalGas}',null,false,null),

-- Tribal
('Agua Caliente Band of Cahuilla Indians','tribal','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Cabazon Band of Cahuilla Indians','tribal','Riverside','{IID}','{SoCalGas}','Indio area: likely IID electric',false,null),
('Morongo Band of Mission Indians','tribal','Riverside','{SCE}','{SoCalGas}',null,false,null),
('Soboba Band of Luiseño Indians','tribal','Riverside','{SCE}','{SoCalGas}',null,false,'Drive folder: "Soboba"'),
('Yuhaaviatam of San Manuel Nation','tribal','San Bernardino','{SCE}','{SoCalGas}',null,false,null),

-- Councils of governments
('CVAG','cog','Riverside','{SCE,IID}','{SoCalGas}',null,false,'Drive folder: "CVAG Office"'),
('SBCOG','cog','San Bernardino','{SCE}','{SoCalGas}',null,false,null),
('WRCOG','cog','Riverside','{SCE}','{SoCalGas}',null,false,'Drive folder: "WRCOG HQ"');
