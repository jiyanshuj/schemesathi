import '../schemes/guidance.dart';

import 'package:flutter/material.dart';

import '../auth/auth.dart';
import 'app_preferences.dart';
import 'form_service.dart';

/// 5-Step Citizen Profile Setup Form matching Stitch Civic Trust & Discovery design
class CitizenProfileSetupPage extends StatefulWidget {
  final String? initialEmail;

  const CitizenProfileSetupPage({super.key, this.initialEmail});

  @override
  State<CitizenProfileSetupPage> createState() =>
      _CitizenProfileSetupPageState();
}

class _CitizenProfileSetupPageState extends State<CitizenProfileSetupPage> {
  int _currentStep = 1; // 1 to 5
  bool _isSubmitting = false;
  bool _isLoadingProfile = true;

  // Design Theme Colors
  static const Color primaryNavy = Color(0xFF0D2A4A);
  static const Color primaryNavyDark = Color(0xFF071B30);
  static const Color slateBorder = Color(0xFFCBD5E1);
  static const Color neutralBg = Color(0xFFF8FAFC);
  static const Color textMain = Color(0xFF0F172A);
  static const Color textMuted = Color(0xFF475569);
  static const Color textSoft = Color(0xFF64748B);
  static const Color accentBlue = Color(0xFF005DB7);

  // STEP 1 CONTROLLERS & STATE
  final TextEditingController _fullNameController = TextEditingController();
  final TextEditingController _dobController = TextEditingController();
  String _selectedGender = '';
  String _selectedMaritalStatus = '';

  // STEP 2 STATE
  String _selectedState = '';
  String _selectedDistrict = '';
  final TextEditingController _otherDistrictController =
      TextEditingController();
  final TextEditingController _tehsilController = TextEditingController();
  String _selectedAreaType = ''; // rural, urban, peri_urban
  String _selectedDomicileStatus = ''; // yes, in_progress, no
  bool _localResidenceOutside = false;
  bool _localResidenceOutsideTouched = false;
  String _selectedOccupation = '';
  String _studyLevel = '';
  String _selectedCourse = '';
  String _institutionType = '';
  final TextEditingController _schoolCollegeController =
      TextEditingController();

  // STEP 4 STATE
  String _socialCategory = '';
  String _casteCertStatus = '';
  String _pwdStatus = '';
  String _minorityStatus = '';
  String _incomeCertStatus = '';

  // STEP 5 STATE: Selected documents set
  final Set<String> _selectedDocuments = {};
  final _income = TextEditingController();
  final _household = TextEditingController();
  List<String> _documents = [];
  bool _consent = false;
  bool _draftSaving = false;
  String? _draftMessage;
  bool _loadFailed = false;
  bool _docsFailed = false;

  final List<String> _statesList = [
    'Andhra Pradesh',
    'Arunachal Pradesh',
    'Assam',
    'Bihar',
    'Chhattisgarh',
    'Goa',
    'Gujarat',
    'Haryana',
    'Himachal Pradesh',
    'Jharkhand',
    'Karnataka',
    'Kerala',
    'Madhya Pradesh',
    'Maharashtra',
    'Manipur',
    'Meghalaya',
    'Mizoram',
    'Nagaland',
    'Odisha',
    'Punjab',
    'Rajasthan',
    'Sikkim',
    'Tamil Nadu',
    'Telangana',
    'Tripura',
    'Uttar Pradesh',
    'Uttarakhand',
    'West Bengal',
    'Delhi (NCT)',
    'Jammu and Kashmir',
    'Ladakh',
    'Andaman and Nicobar Islands',
    'Chandigarh',
    'Dadra and Nagar Haveli and Daman and Diu',
    'Lakshadweep',
    'Puducherry',
  ];

  static const Map<String, List<String>> _stateDistrictsMap = {
    'Andhra Pradesh': [
      'Anantapur',
      'Chittoor',
      'East Godavari',
      'Guntur',
      'Krishna',
      'Kurnool',
      'Prakasam',
      'Srikakulam',
      'Sri Potti Sriramulu Nellore',
      'Visakhapatnam',
      'Vizianagaram',
      'West Godavari',
      'YSR Kadapa',
      'Other',
    ],
    'Arunachal Pradesh': [
      'Tawang',
      'West Kameng',
      'East Kameng',
      'Papum Pare',
      'Lower Subansiri',
      'Upper Subansiri',
      'West Siang',
      'East Siang',
      'Upper Siang',
      'Changlang',
      'Tirap',
      'Other',
    ],
    'Assam': [
      'Baksa',
      'Barpeta',
      'Biswanath',
      'Bongaigaon',
      'Cachar',
      'Charaideo',
      'Chirang',
      'Darrang',
      'Dhemaji',
      'Dhubri',
      'Dibrugarh',
      'Goalpara',
      'Golaghat',
      'Guwahati / Kamrup',
      'Jorhat',
      'Nagaon',
      'Silchar',
      'Sonitpur',
      'Tinsukia',
      'Other',
    ],
    'Bihar': [
      'Araria',
      'Arwal',
      'Aurangabad',
      'Banka',
      'Begusarai',
      'Bhagalpur',
      'Bhojpur',
      'Buxar',
      'Darbhanga',
      'East Champaran',
      'Gaya',
      'Gopalganj',
      'Jamui',
      'Jehanabad',
      'Katihar',
      'Khagaria',
      'Kishanganj',
      'Lakhisarai',
      'Madhepura',
      'Madhubani',
      'Munger',
      'Muzaffarpur',
      'Nalanda',
      'Nawada',
      'Patna',
      'Purnia',
      'Rohtas',
      'Saharsa',
      'Samastipur',
      'Saran',
      'Sheikhpura',
      'Sheohar',
      'Sitamarhi',
      'Siwan',
      'Supaul',
      'Vaishali',
      'West Champaran',
      'Other',
    ],
    'Chhattisgarh': [
      'Balod',
      'Baloda Bazar',
      'Balrampur',
      'Bastar',
      'Bemetara',
      'Bijapur',
      'Bilaspur',
      'Dantewada',
      'Dhamtari',
      'Durg',
      'Gariaband',
      'Janjgir-Champa',
      'Jashpur',
      'Kabirdham',
      'Kanker',
      'Kondagaon',
      'Korba',
      'Koriya',
      'Mahasamund',
      'Mungeli',
      'Narayanpur',
      'Raigarh',
      'Raipur',
      'Rajnandgaon',
      'Sukma',
      'Surajpur',
      'Surguja',
      'Other',
    ],
    'Goa': [
      'North Goa',
      'South Goa',
      'Panaji',
      'Margao',
      'Vasco da Gama',
      'Mapusa',
      'Ponda',
      'Other',
    ],
    'Gujarat': [
      'Ahmedabad',
      'Amreli',
      'Anand',
      'Aravalli',
      'Banaskantha',
      'Bharuch',
      'Bhavnagar',
      'Botad',
      'Chhota Udaipur',
      'Dahod',
      'Dang',
      'Devbhoomi Dwarka',
      'Gandhinagar',
      'Gir Somnath',
      'Jamnagar',
      'Junagadh',
      'Kheda',
      'Kutch',
      'Mahisagar',
      'Mehsana',
      'Morbi',
      'Narmada',
      'Navsari',
      'Panchmahal',
      'Patan',
      'Porbandar',
      'Rajkot',
      'Sabarkantha',
      'Surat',
      'Surendranagar',
      'Tapi',
      'Vadodara',
      'Valsad',
      'Other',
    ],
    'Haryana': [
      'Ambala',
      'Bhiwani',
      'Charkhi Dadri',
      'Faridabad',
      'Fatehabad',
      'Gurugram',
      'Hisar',
      'Jhajjar',
      'Jind',
      'Kaithal',
      'Karnal',
      'Kurukshetra',
      'Mahendragarh',
      'Nuh',
      'Palwal',
      'Panchkula',
      'Panipat',
      'Rewari',
      'Rohtak',
      'Sirsa',
      'Sonipat',
      'Yamunanagar',
      'Other',
    ],
    'Himachal Pradesh': [
      'Bilaspur',
      'Chamba',
      'Hamirpur',
      'Kangra',
      'Kinnaur',
      'Kullu',
      'Lahaul and Spiti',
      'Mandi',
      'Shimla',
      'Sirmaur',
      'Solan',
      'Una',
      'Other',
    ],
    'Jharkhand': [
      'Bokaro',
      'Chatra',
      'Deoghar',
      'Dhanbad',
      'Dumka',
      'East Singhbhum (Jamshedpur)',
      'Garhwa',
      'Giridih',
      'Godda',
      'Gumla',
      'Hazaribagh',
      'Jamtara',
      'Khunti',
      'Koderma',
      'Latehar',
      'Lohardaga',
      'Pakur',
      'Palamu',
      'Ramgarh',
      'Ranchi',
      'Sahibganj',
      'Seraikela Kharsawan',
      'Simdega',
      'West Singhbhum',
      'Other',
    ],
    'Karnataka': [
      'Bagalkot',
      'Ballari',
      'Belagavi',
      'Bengaluru Rural',
      'Bengaluru Urban',
      'Bidar',
      'Chamarajanagar',
      'Chikkaballapura',
      'Chikkamagaluru',
      'Chitradurga',
      'Dakshina Kannada (Mangaluru)',
      'Davanagere',
      'Dharwad (Hubballi)',
      'Gadag',
      'Hassan',
      'Haveri',
      'Kalaburagi',
      'Kodagu',
      'Kolar',
      'Koppal',
      'Mandya',
      'Mysuru',
      'Raichur',
      'Ramanagara',
      'Shivamogga',
      'Tumakuru',
      'Udupi',
      'Uttara Kannada',
      'Vijayapura',
      'Yadgir',
      'Other',
    ],
    'Kerala': [
      'Alappuzha',
      'Ernakulam (Kochi)',
      'Idukki',
      'Kannur',
      'Kasaragod',
      'Kollam',
      'Kottayam',
      'Kozhikode',
      'Malappuram',
      'Palakkad',
      'Pathanamthitta',
      'Thiruvananthapuram',
      'Thrissur',
      'Wayanad',
      'Other',
    ],
    'Madhya Pradesh': [
      'Agar Malwa',
      'Alirajpur',
      'Anuppur',
      'Ashoknagar',
      'Balaghat',
      'Barwani',
      'Betul',
      'Bhind',
      'Bhopal',
      'Burhanpur',
      'Chhatarpur',
      'Chhindwara',
      'Damoh',
      'Datia',
      'Dewas',
      'Dhar',
      'Dindori',
      'Guna',
      'Gwalior',
      'Harda',
      'Hoshangabad (Narmadapuram)',
      'Indore',
      'Jabalpur',
      'Jhabua',
      'Katni',
      'Khandwa',
      'Khargone',
      'Mandla',
      'Mandsaur',
      'Morena',
      'Narsinghpur',
      'Neemuch',
      'Panna',
      'Raisen',
      'Rajgarh',
      'Ratlam',
      'Rewa',
      'Sagar',
      'Satna',
      'Sehore',
      'Seoni',
      'Shahdol',
      'Shajapur',
      'Sheopur',
      'Shivpuri',
      'Sidhi',
      'Singrauli',
      'Tikamgarh',
      'Ujjain',
      'Umaria',
      'Vidisha',
      'Other',
    ],
    'Maharashtra': [
      'Ahmednagar',
      'Akola',
      'Amravati',
      'Aurangabad (Chhatrapati Sambhajinagar)',
      'Beed',
      'Bhandara',
      'Buldhana',
      'Chandrapur',
      'Dhule',
      'Gadchiroli',
      'Gondia',
      'Hingoli',
      'Jalgaon',
      'Jalna',
      'Kolhapur',
      'Latur',
      'Mumbai City',
      'Mumbai Suburban',
      'Nagpur',
      'Nanded',
      'Nandurbar',
      'Nashik',
      'Osmanabad (Dharashiv)',
      'Palghar',
      'Parbhani',
      'Pune',
      'Raigad',
      'Ratnagiri',
      'Sangli',
      'Satara',
      'Sindhudurg',
      'Solapur',
      'Thane',
      'Wardha',
      'Washim',
      'Yavatmal',
      'Other',
    ],
    'Manipur': [
      'Bishnupur',
      'Chandel',
      'Churachandpur',
      'Imphal East',
      'Imphal West',
      'Jiribam',
      'Kakching',
      'Kamjong',
      'Kangpokpi',
      'Noney',
      'Pherzawl',
      'Senapati',
      'Tamenglong',
      'Tengnoupal',
      'Thoubal',
      'Ukhrul',
      'Other',
    ],
    'Meghalaya': [
      'East Garo Hills',
      'East Jaintia Hills',
      'East Khasi Hills (Shillong)',
      'North Garo Hills',
      'Ri Bhoi',
      'South Garo Hills',
      'South West Garo Hills',
      'South West Khasi Hills',
      'West Garo Hills',
      'West Jaintia Hills',
      'West Khasi Hills',
      'Other',
    ],
    'Mizoram': [
      'Aizawl',
      'Champhai',
      'Hnahthial',
      'Khawzawl',
      'Kolasib',
      'Lawngtlai',
      'Lunglei',
      'Mamit',
      'Saiha',
      'Saitual',
      'Serchhip',
      'Other',
    ],
    'Nagaland': [
      'Chumoukedima',
      'Dimapur',
      'Kiphire',
      'Kohima',
      'Longleng',
      'Mokokchung',
      'Mon',
      'Niuland',
      'Noklak',
      'Peren',
      'Phek',
      'Shamator',
      'Tseminyu',
      'Tuensang',
      'Wokha',
      'Zunheboto',
      'Other',
    ],
    'Odisha': [
      'Angul',
      'Balangir',
      'Balasore',
      'Bargarh',
      'Bhadrak',
      'Boudh',
      'Cuttack',
      'Deogarh',
      'Dhenkanal',
      'Gajapati',
      'Ganjam',
      'Jagatsinghpur',
      'Jajpur',
      'Jharsuguda',
      'Kalahandi',
      'Kandhamal',
      'Kendrapara',
      'Kendujhar (Keonjhar)',
      'Khordha (Bhubaneswar)',
      'Koraput',
      'Malkangiri',
      'Mayurbhanj',
      'Nabarangpur',
      'Nayagarh',
      'Nuapada',
      'Puri',
      'Rayagada',
      'Sambalpur',
      'Subarnapur (Sonepur)',
      'Sundargarh',
      'Other',
    ],
    'Punjab': [
      'Amritsar',
      'Barnala',
      'Bathinda',
      'Faridkot',
      'Fatehgarh Sahib',
      'Fazilka',
      'Ferozepur',
      'Gurdaspur',
      'Hoshiarpur',
      'Jalandhar',
      'Kapurthala',
      'Ludhiana',
      'Malerkotla',
      'Mansa',
      'Moga',
      'Muktsar',
      'Pathankot',
      'Patiala',
      'Rupnagar',
      'Sahibzada Ajit Singh Nagar (Mohali)',
      'Sangrur',
      'Shahid Bhagat Singh Nagar (Nawanshahr)',
      'Tarn Taran',
      'Other',
    ],
    'Rajasthan': [
      'Ajmer',
      'Alwar',
      'Banswara',
      'Baran',
      'Barmer',
      'Bharatpur',
      'Bhilwara',
      'Bikaner',
      'Bundi',
      'Chittorgarh',
      'Churu',
      'Dausa',
      'Dholpur',
      'Dungarpur',
      'Hanumangarh',
      'Jaipur',
      'Jaisalmer',
      'Jalore',
      'Jhalawar',
      'Jhunjhunu',
      'Jodhpur',
      'Karauli',
      'Kota',
      'Nagaur',
      'Pali',
      'Pratapgarh',
      'Rajsamand',
      'Sawai Madhopur',
      'Sikar',
      'Sirohi',
      'Sri Ganganagar',
      'Tonk',
      'Udaipur',
      'Other',
    ],
    'Sikkim': [
      'Gangtok',
      'Mangan',
      'Namchi',
      'Gyalshing',
      'Pakyong',
      'Soreng',
      'Other',
    ],
    'Tamil Nadu': [
      'Ariyalur',
      'Chengalpattu',
      'Chennai',
      'Coimbatore',
      'Cuddalore',
      'Dharmapuri',
      'Dindigul',
      'Erode',
      'Kallakurichi',
      'Kanchipuram',
      'Kanyakumari',
      'Karur',
      'Krishnagiri',
      'Madurai',
      'Mayiladuthurai',
      'Nagapattinam',
      'Namakkal',
      'Nilgiris',
      'Perambalur',
      'Pudukkottai',
      'Ramanathapuram',
      'Ranipet',
      'Salem',
      'Sivaganga',
      'Tenkasi',
      'Thanjavur',
      'Theni',
      'Thoothukudi',
      'Tiruchirappalli',
      'Tirunelveli',
      'Tirupathur',
      'Tiruppur',
      'Tiruvallur',
      'Tiruvannamalai',
      'Tiruvarur',
      'Vellore',
      'Viluppuram',
      'Virudhunagar',
      'Other',
    ],
    'Telangana': [
      'Adilabad',
      'Bhadradri Kothagudem',
      'Hyderabad',
      'Jagtial',
      'Jangaon',
      'Jayashankar Bhupalpally',
      'Jogulamba Gadwal',
      'Kamareddy',
      'Karimnagar',
      'Khammam',
      'Komaram Bheem Asifabad',
      'Mahabubabad',
      'Mahbubnagar',
      'Mancherial',
      'Medak',
      'Medchal-Malkajgiri',
      'Mulugu',
      'Nagarkurnool',
      'Nalgonda',
      'Narayanpet',
      'Nirmal',
      'Nizamabad',
      'Peddapalli',
      'Rajanna Sircilla',
      'Rangareddy',
      'Sangareddy',
      'Siddipet',
      'Suryapet',
      'Vikarabad',
      'Wanaparthy',
      'Warangal',
      'Hanamkonda',
      'Yadadri Bhuvanagiri',
      'Other',
    ],
    'Tripura': [
      'Dhalai',
      'Gomati',
      'Khowai',
      'North Tripura',
      'Sepahijala',
      'South Tripura',
      'Unakoti',
      'West Tripura (Agartala)',
      'Other',
    ],
    'Uttar Pradesh': [
      'Agra',
      'Aligarh',
      'Ambedkar Nagar',
      'Amethi',
      'Amroha',
      'Auraiya',
      'Ayodhya (Faizabad)',
      'Azamgarh',
      'Baghpat',
      'Bahraich',
      'Ballia',
      'Balrampur',
      'Banda',
      'Barabanki',
      'Bareilly',
      'Basti',
      'Bhadohi',
      'Bijnor',
      'Budaun',
      'Bulandshahr',
      'Chandauli',
      'Chitrakoot',
      'Deoria',
      'Etah',
      'Etawah',
      'Farrukhabad',
      'Fatehpur',
      'Firozabad',
      'Gautam Buddha Nagar (Noida)',
      'Ghaziabad',
      'Ghazipur',
      'Gonda',
      'Gorakhpur',
      'Hamirpur',
      'Hapur',
      'Hardoi',
      'Hathras',
      'Jalaun',
      'Jaunpur',
      'Jhansi',
      'Kannauj',
      'Kanpur Dehat',
      'Kanpur Nagar',
      'Kasganj',
      'Kaushambi',
      'Kushinagar',
      'Lakhimpur Kheri',
      'Lalitpur',
      'Lucknow',
      'Maharajganj',
      'Mahoba',
      'Mainpuri',
      'Mathura',
      'Mau',
      'Meerut',
      'Mirzapur',
      'Moradabad',
      'Muzaffarnagar',
      'Pilibhit',
      'Pratapgarh',
      'Prayagraj (Allahabad)',
      'Raebareli',
      'Rampur',
      'Saharanpur',
      'Sambhal',
      'Sant Kabir Nagar',
      'Shahjahanpur',
      'Shamli',
      'Shravasti',
      'Siddharthnagar',
      'Sitapur',
      'Sonbhadra',
      'Sultanpur',
      'Unnao',
      'Varanasi',
      'Other',
    ],
    'Uttarakhand': [
      'Almora',
      'Bageshwar',
      'Chamoli',
      'Champawat',
      'Dehradun',
      'Haridwar',
      'Nainital',
      'Pauri Garhwal',
      'Pithoragarh',
      'Rudraprayag',
      'Tehri Garhwal',
      'Udham Singh Nagar',
      'Uttarkashi',
      'Other',
    ],
    'West Bengal': [
      'Alipurduar',
      'Bankura',
      'Birbhum',
      'Cooch Behar',
      'Dakshin Dinajpur',
      'Darjeeling',
      'Hooghly',
      'Howrah',
      'Jalpaiguri',
      'Jhargram',
      'Kalimpong',
      'Kolkata',
      'Malda',
      'Murshidabad',
      'Nadia',
      'North 24 Parganas',
      'Paschim Bardhaman',
      'Paschim Medinipur',
      'Purba Bardhaman',
      'Purba Medinipur',
      'Purulia',
      'South 24 Parganas',
      'Uttar Dinajpur',
      'Other',
    ],
    'Delhi (NCT)': [
      'Central Delhi',
      'East Delhi',
      'New Delhi',
      'North Delhi',
      'North East Delhi',
      'North West Delhi',
      'Shahdara',
      'South Delhi',
      'South East Delhi',
      'South West Delhi',
      'West Delhi',
      'Other',
    ],
    'Jammu and Kashmir': [
      'Anantnag',
      'Bandipora',
      'Baramulla',
      'Budgam',
      'Doda',
      'Ganderbal',
      'Jammu',
      'Kathua',
      'Kishtwar',
      'Kulgam',
      'Kupwara',
      'Poonch',
      'Pulwama',
      'Rajouri',
      'Ramban',
      'Reasi',
      'Samba',
      'Shopian',
      'Srinagar',
      'Udhampur',
      'Other',
    ],
    'Ladakh': ['Leh', 'Kargil', 'Other'],
  };

  List<String> get _currentDistricts {
    return _stateDistrictsMap[_selectedState] ?? ['Other'];
  }

  static const Map<String, List<String>> _levelToCoursesMap = {
    'School': [
      'Primary School (Class 1st to 5th)',
      'Upper Primary / Middle School (Class 6th to 8th)',
      'Class 9th (Secondary School)',
      'Class 10th (Matriculation)',
      'Class 11th - Science (PCM / PCB)',
      'Class 11th - Commerce',
      'Class 11th - Arts / Humanities',
      'Class 12th - Science (PCM / PCB)',
      'Class 12th - Commerce',
      'Class 12th - Arts / Humanities',
    ],
    'College / University': [
      'B.Tech / B.E (Engineering)',
      'B.Sc (Bachelor of Science)',
      'B.A (Bachelor of Arts)',
      'B.Com (Bachelor of Commerce)',
      'BBA / BMS (Management)',
      'BCA (Computer Applications)',
      'MBBS / BDS / AYUSH (Medical / Dental)',
      'B.Pharm (Pharmacy)',
      'LLB / Integrated Law',
      'B.Ed / D.El.Ed (Education)',
      'M.Tech / M.E',
      'M.Sc (Master of Science)',
      'M.A (Master of Arts)',
      'M.Com (Master of Commerce)',
      'MBA / PGDM (Management)',
      'MCA (Computer Applications)',
      'MD / MS / MDS (Medical Postgrad)',
      'Doctoral Scholar / PhD Research',
      'Other Degree Course',
    ],
    'ITI / Polytechnic': [
      'Polytechnic Diploma (Engineering & Tech)',
      'Polytechnic Diploma (Non-Engineering)',
      'ITI Trade - Electrician',
      'ITI Trade - Fitter / Turner / Machinist',
      'ITI Trade - Welder / Plumber',
      'ITI Trade - Computer Operator (COPA)',
      'ITI Trade - Diesel Mechanic / Motor Vehicle',
      'Vocational / Skill Development Certificate',
      'Other Technical Diploma',
    ],
  };

  List<String> get _currentCourses {
    return _levelToCoursesMap[_studyLevel] ??
        [
          'Class 10th (Matriculation)',
          'Class 12th (Higher Secondary)',
          'Undergraduate Degree',
          'Postgraduate Degree',
          'Other Course',
        ];
  }

  final List<String> _categoriesList = [
    'General (Unreserved)',
    'OBC (Other Backward Class)',
    'SC (Scheduled Caste)',
    'ST (Scheduled Tribe)',
    'EWS (Economically Weaker Section)',
    'Not Sure / General / Unspecified',
  ];

  @override
  void initState() {
    super.initState();
    _loadExistingProfile();
  }

  /// Loads the citizen's single persistent profile from backend MongoDB
  Future<void> _loadExistingProfile() async {
    final auth = ClerkAuthService.instance;

    try {
      final saved = await FormService.request('/profile');
      final profile = {...saved, ...?saved['draft'] as Map<String, dynamic>?};
      if (mounted) {
        _income.text = profile['annual_income']?.toString() ?? '';
        _household.text = profile['household_size']?.toString() ?? '';
        _consent = [
          'social_category',
          'pwd_status',
          'minority_status',
        ].any((key) => (profile[key] ?? '').toString().isNotEmpty);
      }
      if (mounted) {
        setState(() {
          if (profile['full_name'] != null &&
              profile['full_name'].toString().trim().isNotEmpty) {
            _fullNameController.text = profile['full_name'].toString().trim();
          } else if (auth.userName.isNotEmpty && auth.userName != 'Citizen') {
            _fullNameController.text = auth.userName;
          }

          if (profile['dob'] != null &&
              profile['dob'].toString().trim().isNotEmpty) {
            _dobController.text = profile['dob'].toString().trim();
          }

          if (profile['gender'] != null) {
            _selectedGender = profile['gender'].toString();
          }

          if (profile['marital_status'] != null) {
            _selectedMaritalStatus = profile['marital_status'].toString();
          }

          if (profile['state'] != null &&
              _statesList.contains(profile['state'])) {
            _selectedState = profile['state'].toString();
          }

          if ((profile['district'] ?? '').toString().isNotEmpty) {
            final dist = profile['district'].toString();
            if (_currentDistricts.contains(dist)) {
              _selectedDistrict = dist;
            } else {
              _selectedDistrict = 'Other';
              _otherDistrictController.text = dist;
            }
          }

          if (profile['tehsil'] != null) {
            _tehsilController.text = profile['tehsil'].toString();
          }

          if (profile['area_type'] != null) {
            _selectedAreaType = profile['area_type'].toString();
          }

          if (profile['domicile_status'] != null) {
            _selectedDomicileStatus = profile['domicile_status'].toString();
          }

          if (profile['local_residence_outside'] != null) {
            _localResidenceOutside = profile['local_residence_outside'] == true;
            _localResidenceOutsideTouched = true;
          }

          if (profile['occupation'] != null) {
            _selectedOccupation = profile['occupation'].toString();
          }

          if (profile['study_level'] != null) {
            _studyLevel = profile['study_level'].toString();
          }

          if (profile['education_course'] != null) {
            final c = profile['education_course'].toString();
            if (_currentCourses.contains(c)) {
              _selectedCourse = c;
            } else if (_currentCourses.isNotEmpty) {
              _selectedCourse = '';
            }
          }

          if (profile['institution_type'] != null) {
            _institutionType = profile['institution_type'].toString();
          }

          if (profile['school_or_college_name'] != null) {
            _schoolCollegeController.text = profile['school_or_college_name']
                .toString();
          }

          if (profile['social_category'] != null &&
              _categoriesList.contains(profile['social_category'])) {
            _socialCategory = profile['social_category'].toString();
          }

          if (profile['caste_certificate_status'] != null) {
            _casteCertStatus = profile['caste_certificate_status'].toString();
          }

          if (profile['pwd_status'] != null) {
            _pwdStatus = profile['pwd_status'].toString();
          }

          if (profile['minority_status'] != null) {
            _minorityStatus = profile['minority_status'].toString();
          }

          if (profile['income_certificate_status'] != null) {
            _incomeCertStatus = profile['income_certificate_status'].toString();
          }

          if (profile['documents'] is List) {
            _selectedDocuments.clear();
            for (var doc in profile['documents']) {
              if (doc is String && doc.isNotEmpty) {
                _selectedDocuments.add(doc);
              }
            }
          }
        });
      }
    } catch (_) {
      _loadFailed = true;
    }
    if (mounted) {
      setState(() => _isLoadingProfile = false);
    }
  }

  @override
  void dispose() {
    _fullNameController.dispose();
    _dobController.dispose();
    _otherDistrictController.dispose();
    _tehsilController.dispose();
    _income.dispose();
    _household.dispose();
    _schoolCollegeController.dispose();
    super.dispose();
  }

  Future<void> _selectDateOfBirth(BuildContext context) async {
    DateTime initialDate = DateTime(2000, 1, 1);
    final text = _dobController.text.trim();
    if (text.isNotEmpty) {
      try {
        final parts = text.replaceAll('-', '/').replaceAll(' ', '').split('/');
        if (parts.length == 3) {
          int d = int.parse(parts[0]);
          int m = int.parse(parts[1]);
          int y = int.parse(parts[2]);
          initialDate = parts[0].length == 4
              ? DateTime(d, m, y)
              : DateTime(y, m, d);
        }
      } catch (_) {}
    }

    final DateTime? picked = await showDatePicker(
      context: context,
      initialDate:
          initialDate.isAfter(DateTime.now()) || initialDate.year < 1920
          ? null
          : initialDate,
      firstDate: DateTime(1920),
      lastDate: DateTime.now(),
      helpText: 'SELECT YOUR DATE OF BIRTH',
      builder: (context, child) {
        return Theme(
          data: Theme.of(context).copyWith(
            colorScheme: const ColorScheme.light(
              primary: primaryNavy,
              onPrimary: Colors.white,
              onSurface: textMain,
            ),
            textButtonTheme: TextButtonThemeData(
              style: TextButton.styleFrom(foregroundColor: primaryNavy),
            ),
          ),
          child: child!,
        );
      },
    );

    if (picked != null) {
      final day = picked.day.toString().padLeft(2, '0');
      final month = picked.month.toString().padLeft(2, '0');
      final year = picked.year.toString();
      setState(() {
        _dobController.text = '$day / $month / $year';
      });
    }
  }

  void _nextStep() {
    if (_currentStep == 3 &&
        ((_household.text.isNotEmpty &&
                (int.tryParse(_household.text) ?? 0) < 1) ||
            (_income.text.isNotEmpty &&
                !RegExp(r'^[0-9]+([.][0-9]+)?$').hasMatch(_income.text)))) {
      _showError('Use numbers or leave these fields blank.');
      return;
    }
    if (_currentStep == 4) _loadDocuments();
    if (_currentStep < 5) {
      setState(() {
        _currentStep++;
        _draftMessage = null;
      });
    } else {
      _submitForm();
    }
  }

  void _prevStep() {
    if (_currentStep > 1) {
      setState(() => _currentStep--);
    } else {
      Navigator.of(context).maybePop();
    }
  }

  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message), backgroundColor: Colors.redAccent),
    );
  }

  CitizenFormData _formData() {
    final effectiveDistrict = _selectedDistrict == 'Other'
        ? (_otherDistrictController.text.trim().isNotEmpty
              ? _otherDistrictController.text.trim()
              : '')
        : _selectedDistrict;

    final auth = ClerkAuthService.instance;
    final effectiveEmail = widget.initialEmail ?? auth.userEmail;
    final clerkUid = auth.clerkUserId;

    return CitizenFormData(
      fullName: _fullNameController.text.trim(),
      dob: _dobController.text.trim(),
      gender: _selectedGender,
      maritalStatus: _selectedMaritalStatus,
      state: _selectedState,
      district: effectiveDistrict,
      tehsil: _tehsilController.text.trim(),
      areaType: _selectedAreaType,
      domicileStatus: _selectedDomicileStatus,
      localResidenceOutside: _localResidenceOutside,
      householdSize: int.tryParse(_household.text),
      language: AppPreferences.instance.currentLanguage,
      occupation: _selectedOccupation,
      studyLevel: _selectedOccupation == 'Student' ? _studyLevel : '',
      educationCourse: _selectedOccupation == 'Student' ? _selectedCourse : '',
      institutionType: _selectedOccupation == 'Student' ? _institutionType : '',
      schoolOrCollegeName: _selectedOccupation == 'Student'
          ? _schoolCollegeController.text.trim()
          : '',
      socialCategory: _consent ? _socialCategory : '',
      casteCertificateStatus: _consent ? _casteCertStatus : '',
      pwdStatus: _consent ? _pwdStatus : '',
      minorityStatus: _consent ? _minorityStatus : '',
      incomeCertificateStatus: _consent ? _incomeCertStatus : '',
      annualIncome: _income.text.trim(),
      documents: _selectedDocuments.toList(),
      email: effectiveEmail,
      clerkUserId: clerkUid,
    );
  }

  Future<void> _saveDraft() async {
    if (_draftSaving || _isSubmitting) return;
    setState(() {
      _draftSaving = true;
      _draftMessage = null;
    });
    final res = await FormService.instance.updateProfile({
      'draft': _formData().toJson(),
    });
    if (mounted) {
      setState(() {
        _draftSaving = false;
        _draftMessage = res == null
            ? 'Draft could not be saved'
            : 'Draft saved';
      });
    }
  }

  Future<void> _submitForm() async {
    if (_isSubmitting || _draftSaving) return;
    setState(() => _isSubmitting = true);
    try {
      final result = await FormService.instance.submitCitizenProfile(
        _formData(),
      );
      await AppPreferences.instance.setStateName(
        _selectedState.isEmpty ? 'All States' : _selectedState,
      );
      if (!mounted) return;

      final message = result['message'] ?? 'Profile Saved Successfully!';
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('✓ $message Searching matching schemes...'),
          backgroundColor: primaryNavy,
          duration: const Duration(seconds: 2),
        ),
      );

      Navigator.of(context).pushNamedAndRemoveUntil(
        '/home',
        (_) => false,
        arguments: _fullNameController.text.trim().isNotEmpty
            ? _fullNameController.text.trim()
            : null,
      );
    } catch (e) {
      if (!mounted) return;
      _showError('Error saving profile: $e');
    } finally {
      if (mounted) {
        setState(() => _isSubmitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loadFailed) {
      return Scaffold(
        appBar: AppBar(),
        body: Center(
          child: OutlinedButton(
            onPressed: () {
              setState(() {
                _loadFailed = false;
                _isLoadingProfile = true;
              });
              _loadExistingProfile();
            },
            child: const Text('Cannot load profile. Retry'),
          ),
        ),
      );
    }
    if (_isLoadingProfile) {
      return Scaffold(
        backgroundColor: neutralBg,
        appBar: _buildHeader(),
        body: const Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              CircularProgressIndicator(color: primaryNavy),
              SizedBox(height: 16),
              Text(
                'Loading your profile...',
                style: TextStyle(
                  fontFamily: 'Plus Jakarta Sans',
                  fontSize: 15,
                  fontWeight: FontWeight.w600,
                  color: textMuted,
                ),
              ),
            ],
          ),
        ),
      );
    }

    return Scaffold(
      backgroundColor: neutralBg,
      appBar: _buildHeader(),
      body: SafeArea(
        child: Column(
          children: [
            _buildProgressBar(),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.white,
                border: Border(
                  bottom: BorderSide(color: slateBorder.withValues(alpha: 0.45)),
                ),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: _draftMessage != null
                        ? Row(
                            children: [
                              Icon(
                                _draftMessage!.contains('saved')
                                    ? Icons.check_circle_outline_rounded
                                    : Icons.error_outline_rounded,
                                size: 15,
                                color: _draftMessage!.contains('saved')
                                    ? const Color(0xFF15803D)
                                    : Colors.redAccent,
                              ),
                              const SizedBox(width: 6),
                              Flexible(
                                child: Text(
                                  _draftMessage!,
                                  style: TextStyle(
                                    fontSize: 12,
                                    fontWeight: FontWeight.w600,
                                    color: _draftMessage!.contains('saved')
                                        ? const Color(0xFF15803D)
                                        : Colors.redAccent,
                                  ),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          )
                        : const Text(
                            'Optional fields — progress can be saved anytime',
                            style: TextStyle(fontSize: 11.5, color: textSoft),
                            overflow: TextOverflow.ellipsis,
                          ),
                  ),
                  TextButton.icon(
                    onPressed: _isSubmitting || _draftSaving ? null : _saveDraft,
                    style: TextButton.styleFrom(
                      foregroundColor: primaryNavy,
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      minimumSize: Size.zero,
                      tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    icon: const Icon(Icons.save_outlined, size: 16),
                    label: Text(
                      label('draft'),
                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 760),
                  child: SingleChildScrollView(
                physics: const BouncingScrollPhysics(),
                padding: const EdgeInsets.symmetric(
                  horizontal: 16,
                  vertical: 16,
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (_currentStep == 1) _buildStep1PersonalDetails(),
                    if (_currentStep == 2) _buildStep2ResidenceDetails(),
                    if (_currentStep == 3) _buildStep3OccupationStudy(),
                    if (_currentStep == 4) ...[
                      _buildStepHeader(
                        badge: 'Step 4 of 5: Special Eligibility',
                        title: 'Optional matching details',
                        subtitle:
                            'Share only what you want us to use for matching.',
                      ),
                      const SizedBox(height: 16),
                      Material(
                        color: _consent
                            ? const Color(0xFFEFF4FF)
                            : Colors.white,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(8),
                          side: BorderSide(
                            color: _consent ? primaryNavy : slateBorder,
                            width: _consent ? 1.5 : 1.0,
                          ),
                        ),
                        child: SwitchListTile(
                          activeThumbColor: primaryNavy,
                          title: const Text(
                            'Include optional social and disability details',
                            style: TextStyle(
                              fontSize: 13.5,
                              fontWeight: FontWeight.w700,
                              color: primaryNavyDark,
                            ),
                          ),
                          subtitle: const Text(
                            'Only share these for matching. Switch off to omit them.',
                            style: TextStyle(fontSize: 11.5, color: textSoft),
                          ),
                          value: _consent,
                          onChanged: (v) => setState(() => _consent = v),
                        ),
                      ),
                      if (_consent) ...[
                        const SizedBox(height: 20),
                        _buildStep4SpecialEligibility(),
                      ],
                    ],
                    if (_currentStep == 5) _buildStep5DocumentsReview(),
                    const SizedBox(height: 16),
                  ],
                ),
                  ),
                ),
              ),
            ),
            _buildBottomActionBar(),
          ],
        ),
      ),
    );
  }

  void _showFormLanguageDialog() {
    final langs = AppPreferences.supportedLanguages;
    showModalBottomSheet(
      context: context,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      backgroundColor: Colors.white,
      builder: (ctx) {
        final currentLang = AppPreferences.instance.currentLanguage;
        return SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Padding(
                padding: EdgeInsets.all(16.0),
                child: Text(
                  'Select Language / भाषा चुनें',
                  style: TextStyle(
                    fontFamily: 'Plus Jakarta Sans',
                    fontSize: 16,
                    fontWeight: FontWeight.w700,
                    color: primaryNavyDark,
                  ),
                ),
              ),
              const Divider(height: 1),
              Expanded(
                child: ListView.builder(
                  shrinkWrap: true,
                  itemCount: langs.length,
                  itemBuilder: (ctx, i) {
                    final l = langs[i];
                    final isSel = l == currentLang;
                    return ListTile(
                      title: Text(
                        l,
                        style: TextStyle(
                          fontFamily: 'Plus Jakarta Sans',
                          fontWeight: isSel ? FontWeight.w700 : FontWeight.w500,
                          color: isSel ? primaryNavy : textMain,
                        ),
                      ),
                      trailing: isSel
                          ? const Icon(
                              Icons.check_circle_rounded,
                              color: primaryNavy,
                            )
                          : null,
                      onTap: () async {
                        Navigator.pop(ctx);
                        final auth = ClerkAuthService.instance;
                        await AppPreferences.instance.setLanguage(
                          l,
                          email: auth.userEmail,
                          clerkUserId: auth.clerkUserId,
                        );
                        if (mounted) {
                          setState(() {});
                          ScaffoldMessenger.of(context).showSnackBar(
                            SnackBar(
                              content: Text('✓ Language set to $l'),
                              backgroundColor: primaryNavy,
                              behavior: SnackBarBehavior.floating,
                              duration: const Duration(seconds: 1),
                            ),
                          );
                        }
                      },
                    );
                  },
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  // APP BAR
  PreferredSizeWidget _buildHeader() {
    final curLang = AppPreferences.instance.currentLanguage;
    final langLabel = curLang == 'English' ? 'EN | हिं' : curLang;

    return AppBar(
      elevation: 0.5,
      backgroundColor: Colors.white,
      leading: IconButton(
        icon: const Icon(Icons.arrow_back, color: primaryNavyDark),
        onPressed: _prevStep,
      ),
      titleSpacing: 0,
      title: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(
              color: primaryNavy.withValues(alpha: 0.08),
              borderRadius: BorderRadius.circular(8),
            ),
            child: const Icon(
              Icons.account_balance,
              size: 20,
              color: primaryNavy,
            ),
          ),
          const SizedBox(width: 10),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'SchemeSathi',
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w700,
                  color: primaryNavyDark,
                ),
              ),
              Text(
                'Step $_currentStep of 5',
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w500,
                  color: textSoft,
                ),
              ),
            ],
          ),
        ],
      ),
      actions: [
        GestureDetector(
          onTap: _showFormLanguageDialog,
          child: Container(
            margin: const EdgeInsets.symmetric(vertical: 12, horizontal: 16),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
            decoration: BoxDecoration(
              border: Border.all(color: slateBorder),
              borderRadius: BorderRadius.circular(6),
              color: Colors.white,
            ),
            child: Center(
              child: Text(
                langLabel,
                style: const TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w600,
                  color: textMain,
                ),
              ),
            ),
          ),
        ),
      ],
    );
  }

  // PROGRESS BAR
  Widget _buildProgressBar() {
    final double percent = _currentStep / 5.0;
    return Column(
      children: [
        LinearProgressIndicator(
          value: percent,
          minHeight: 4,
          backgroundColor: slateBorder.withValues(alpha: 0.4),
          valueColor: const AlwaysStoppedAnimation<Color>(primaryNavy),
        ),
      ],
    );
  }

  // BOTTOM NAVIGATION BAR
  Widget _buildBottomActionBar() {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: Colors.white,
        border: Border(
          top: BorderSide(color: slateBorder.withValues(alpha: 0.6)),
        ),
      ),
      child: Row(
        children: [
          if (_currentStep > 1) ...[
            Expanded(
              flex: 1,
              child: OutlinedButton(
                onPressed: _prevStep,
                style: OutlinedButton.styleFrom(
                  side: const BorderSide(color: slateBorder),
                  padding: const EdgeInsets.symmetric(vertical: 14),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(8),
                  ),
                ),
                child: const Text(
                  'Back',
                  style: TextStyle(
                    color: textMain,
                    fontWeight: FontWeight.w600,
                    fontSize: 14,
                  ),
                ),
              ),
            ),
            const SizedBox(width: 12),
          ],
          Expanded(
            flex: 2,
            child: ElevatedButton(
              onPressed: _isSubmitting ? null : _nextStep,
              style: ElevatedButton.styleFrom(
                backgroundColor: primaryNavy,
                padding: const EdgeInsets.symmetric(vertical: 14),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(8),
                ),
                elevation: 0,
              ),
              child: _isSubmitting
                  ? const SizedBox(
                      width: 20,
                      height: 20,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        valueColor: AlwaysStoppedAnimation<Color>(Colors.white),
                      ),
                    )
                  : Text(
                      _currentStep == 5 ? label('submit') : label('next'),
                      style: const TextStyle(
                        color: Colors.white,
                        fontWeight: FontWeight.w700,
                        fontSize: 14,
                      ),
                    ),
            ),
          ),
        ],
      ),
    );
  }

  // =========================================================================
  // STEP 1: PERSONAL DETAILS
  // =========================================================================
  Widget _buildStep1PersonalDetails() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildStepHeader(
          badge: 'Step 1 of 5: Personal Details',
          title: 'Basic Demographics',
          subtitle:
              'Enter personal details for age and eligibility qualification.',
        ),
        const SizedBox(height: 20),

        // Full Legal Name
        _buildFieldLabel('Preferred name (optional)', required: false),
        const SizedBox(height: 4),
        const Text(
          'A nickname is enough. Leave blank if you prefer.',
          style: TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 8),
        _buildTextField(
          controller: _fullNameController,
          hint: 'e.g., Rahul Sharma',
          prefixIcon: Icons.person_outline,
        ),
        const SizedBox(height: 20),

        // Date of Birth
        _buildFieldLabel('Date of Birth', required: false),
        const SizedBox(height: 4),
        const Text(
          'Used to determine age-specific scheme eligibility (e.g., youth, senior citizen programs).',
          style: TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 8),
        InkWell(
          onTap: () => _selectDateOfBirth(context),
          borderRadius: BorderRadius.circular(8),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: slateBorder),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.calendar_month_rounded,
                  color: primaryNavy,
                  size: 20,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    _dobController.text.trim().isNotEmpty
                        ? _dobController.text.trim()
                        : 'Select Date of Birth (DD / MM / YYYY)',
                    style: TextStyle(
                      fontSize: 14,
                      color: _dobController.text.trim().isNotEmpty
                          ? textMain
                          : textSoft,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 8,
                    vertical: 4,
                  ),
                  decoration: BoxDecoration(
                    color: primaryNavy.withValues(alpha: 0.08),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: const Text(
                    'Pick Date',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: primaryNavy,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 20),

        // Gender selection
        _buildFieldLabel('Gender', required: false),
        const SizedBox(height: 4),
        const Text(
          'Select gender as recorded on your government-issued identity.',
          style: TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 10),
        Column(
          children: ['Male', 'Female', 'Transgender', 'Other'].map((gender) {
            final isSelected = _selectedGender == gender;
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: InkWell(
                onTap: () => setState(() => _selectedGender = gender),
                borderRadius: BorderRadius.circular(8),
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 12,
                  ),
                  decoration: BoxDecoration(
                    color: isSelected ? primaryNavy : Colors.white,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(
                      color: isSelected ? primaryNavy : slateBorder,
                    ),
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        gender,
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                          color: isSelected ? Colors.white : textMain,
                        ),
                      ),
                      Icon(
                        isSelected
                            ? Icons.check_circle
                            : Icons.radio_button_off,
                        color: isSelected ? Colors.white : textSoft,
                        size: 20,
                      ),
                    ],
                  ),
                ),
              ),
            );
          }).toList(),
        ),
        const SizedBox(height: 16),

        // Marital Status
        _buildFieldLabel('Marital Status', required: false),
        const SizedBox(height: 4),
        const Text(
          'Determines eligibility for dependent, family pension, and household benefits.',
          style: TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children:
              [
                'Never Married',
                'Married',
                'Widowed',
                'Divorced / Separated',
                'Prefer Not to Disclose',
              ].map((status) {
                final isSelected = _selectedMaritalStatus == status;
                return ChoiceChip(
                  label: Text(status),
                  selected: isSelected,
                  onSelected: (val) {
                    if (val) setState(() => _selectedMaritalStatus = status);
                  },
                  selectedColor: primaryNavy,
                  backgroundColor: Colors.white,
                  labelStyle: TextStyle(
                    color: isSelected ? Colors.white : textMain,
                    fontWeight: FontWeight.w600,
                    fontSize: 12,
                  ),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(8),
                    side: BorderSide(
                      color: isSelected ? primaryNavy : slateBorder,
                    ),
                  ),
                );
              }).toList(),
        ),
        const SizedBox(height: 24),

        _buildPrivacyNotice(),
      ],
    );
  }

  // =========================================================================
  // STEP 2: RESIDENCE DETAILS
  // =========================================================================
  Widget _buildStep2ResidenceDetails() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildStepHeader(
          badge: 'Step 2 of 5: Residence Details',
          title: 'Citizen Entitlements',
          subtitle: 'Enter location and residential status to determine regional entitlement criteria.',
        ),
        const SizedBox(height: 20),

        // State Dropdown
        _buildFieldLabel('State / Union Territory ', required: false),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: slateBorder),
          ),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<String>(
              isExpanded: true,
              value: _selectedState.isEmpty ? null : _selectedState,
              hint: const Text('Choose state (optional)'),
              items: _statesList
                  .map((s) => DropdownMenuItem(value: s, child: Text(s)))
                  .toList(),
              onChanged: (val) {
                if (val != null) {
                  setState(() {
                    _selectedState = val;
                    final districts = _currentDistricts;
                    if (!districts.contains(_selectedDistrict)) {
                      _selectedDistrict = '';
                    }
                  });
                }
              },
            ),
          ),
        ),
        const SizedBox(height: 20),

        // District Dropdown
        _buildFieldLabel(
          'District / City (Filtered by State)',
          required: false,
        ),
        const SizedBox(height: 4),
        Text(
          'Select a district or choose "Other" to enter manually.',
          style: const TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: slateBorder),
          ),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<String>(
              isExpanded: true,
              value: _currentDistricts.contains(_selectedDistrict)
                  ? _selectedDistrict
                  : null,
              hint: const Text('Choose district (optional)'),
              items: _currentDistricts
                  .map((d) => DropdownMenuItem(value: d, child: Text(d)))
                  .toList(),
              onChanged: (val) {
                if (val != null) setState(() => _selectedDistrict = val);
              },
            ),
          ),
        ),

        // If "Other" is chosen, reveal custom District / City text input
        if (_selectedDistrict == 'Other') ...[
          const SizedBox(height: 12),
          _buildFieldLabel('Enter District / City Name ', required: false),
          const SizedBox(height: 6),
          _buildTextField(
            controller: _otherDistrictController,
            hint: 'e.g., Your District or Municipal City in $_selectedState',
            prefixIcon: Icons.location_on_outlined,
          ),
        ],
        const SizedBox(height: 20),

        // Tehsil
        _buildFieldLabel('Tehsil / Block / Sub-district (Optional)'),
        const SizedBox(height: 8),
        _buildTextField(
          controller: _tehsilController,
          hint: 'Leave blank if not sure',
          prefixIcon: Icons.location_city_outlined,
        ),
        const SizedBox(height: 20),

        // Area Type
        _buildFieldLabel('Area Type ', required: false),
        const SizedBox(height: 10),
        _buildRadioCard(
          title: 'Rural',
          desc: 'Village / Gram Panchayat',
          icon: Icons.landscape_outlined,
          value: 'rural',
          groupValue: _selectedAreaType,
          onChanged: (v) => setState(() => _selectedAreaType = v!),
        ),
        _buildRadioCard(
          title: 'Urban',
          desc: 'City / Town / Nagar Nigam / Palika',
          icon: Icons.location_city,
          value: 'urban',
          groupValue: _selectedAreaType,
          onChanged: (v) => setState(() => _selectedAreaType = v!),
        ),
        _buildRadioCard(
          title: 'Not Sure / Peri-Urban',
          desc: 'Suburban fringe, census town, or undetermined',
          icon: Icons.help_outline,
          value: 'peri_urban',
          groupValue: _selectedAreaType,
          onChanged: (v) => setState(() => _selectedAreaType = v!),
        ),
        const SizedBox(height: 20),

        // Domicile status
        _buildFieldLabel('State Domicile Certificate (Niwas Praman Patra)'),
        const SizedBox(height: 10),
        _buildRadioCard(
          title: 'Yes (Available)',
          desc: 'I have my certificate',
          icon: Icons.verified_outlined,
          value: 'yes',
          groupValue: _selectedDomicileStatus,
          onChanged: (v) => setState(() => _selectedDomicileStatus = v!),
        ),
        _buildRadioCard(
          title: 'Applied / In Progress',
          desc: 'Applied via Lok Seva Kendra or Tehsil office',
          icon: Icons.pending_actions_outlined,
          value: 'in_progress',
          groupValue: _selectedDomicileStatus,
          onChanged: (v) => setState(() => _selectedDomicileStatus = v!),
        ),
        _buildRadioCard(
          title: 'Do not have',
          desc: 'Check the scheme for accepted alternatives',
          icon: Icons.cancel_outlined,
          value: 'no',
          groupValue: _selectedDomicileStatus,
          onChanged: (v) => setState(() => _selectedDomicileStatus = v!),
        ),
        const SizedBox(height: 16),

        // Local Residence Checkbox
        CheckboxListTile(
          contentPadding: EdgeInsets.zero,
          value: _localResidenceOutside,
          activeColor: primaryNavy,
          onChanged: (val) => setState(() {
            _localResidenceOutsideTouched = true;
            _localResidenceOutside = val ?? false;
          }),
          title: const Text(
            'Current Local Residence Certificate (if residing outside native state)',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: textMain,
            ),
          ),
          subtitle: const Text(
            'Applicable if currently residing in a different state from your native domicile.',
            style: TextStyle(fontSize: 11, color: textSoft),
          ),
          controlAffinity: ListTileControlAffinity.leading,
        ),
        const SizedBox(height: 16),
      ],
    );
  }

  // =========================================================================
  // STEP 3: OCCUPATION & STUDY
  // =========================================================================
  Widget _buildStep3OccupationStudy() {
    final occupations = [
      {
        'title': 'Student',
        'desc': 'Enrolled in school or higher ed',
        'icon': Icons.school_outlined,
      },
      {
        'title': 'Salaried Employee',
        'desc': 'Formal or private payroll',
        'icon': Icons.badge_outlined,
      },
      {
        'title': 'Self-Employed',
        'desc': 'Independent trade / freelance',
        'icon': Icons.handyman_outlined,
      },
      {
        'title': 'Business Owner',
        'desc': 'MSME, shop, registered firm',
        'icon': Icons.storefront_outlined,
      },
      {
        'title': 'Farmer',
        'desc': 'Cultivator or tenant farmer',
        'icon': Icons.agriculture_outlined,
      },
      {
        'title': 'Daily Wage / Labor',
        'desc': 'Manual or casual worker',
        'icon': Icons.engineering_outlined,
      },
      {
        'title': 'Unemployed',
        'desc': 'Seeking job or skilling',
        'icon': Icons.search_outlined,
      },
      {
        'title': 'Homemaker',
        'desc': 'Household care provider',
        'icon': Icons.home_outlined,
      },
      {
        'title': 'Retired / Pensioner',
        'desc': 'Senior / pension beneficiary',
        'icon': Icons.elderly_outlined,
      },
      {
        'title': 'Not Sure / Other',
        'desc': 'Unlisted, uncertain, or mixed',
        'icon': Icons.more_horiz_outlined,
      },
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildStepHeader(
          badge: 'Step 3 of 5: Occupation & Education',
          title: 'Current Occupation & Enrolment',
          subtitle: 'Select your current occupation to reveal category-specific qualification questions.',
        ),
        const SizedBox(height: 20),

        _buildFieldLabel('Primary Occupation', required: false),
        const SizedBox(height: 10),
        GridView.builder(
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: 2,
            crossAxisSpacing: 10,
            mainAxisSpacing: 10,
            childAspectRatio: 1.45,
          ),
          itemCount: occupations.length,
          itemBuilder: (context, i) {
            final occ = occupations[i];
            final title = occ['title'] as String;
            final isSelected = _selectedOccupation == title;
            return InkWell(
              onTap: () => setState(() => _selectedOccupation = title),
              borderRadius: BorderRadius.circular(8),
              child: Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: isSelected ? primaryNavy : Colors.white,
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(
                    color: isSelected ? primaryNavy : slateBorder,
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      occ['icon'] as IconData,
                      color: isSelected ? Colors.white : primaryNavy,
                      size: 22,
                    ),
                    const SizedBox(height: 6),
                    Text(
                      title,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                        color: isSelected ? Colors.white : textMain,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      occ['desc'] as String,
                      style: TextStyle(
                        fontSize: 10,
                        color: isSelected ? Colors.white70 : textSoft,
                      ),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
            );
          },
        ),
        const SizedBox(height: 24),

        // Conditional Student Fields
        if (_selectedOccupation == 'Student') ...[
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: slateBorder),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: const [
                    Icon(Icons.school, color: primaryNavy, size: 20),
                    SizedBox(width: 8),
                    Text(
                      'Student & Education Details',
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                        color: primaryNavyDark,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 16),

                _buildFieldLabel('Where are you studying?'),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children:
                      [
                        'School',
                        'College / University',
                        'ITI / Polytechnic',
                      ].map((lvl) {
                        final isSel = _studyLevel == lvl;
                        return ChoiceChip(
                          label: Text(lvl),
                          selected: isSel,
                          onSelected: (val) {
                            if (val) {
                              setState(() {
                                _studyLevel = lvl;
                                final courses = _currentCourses;
                                if (!courses.contains(_selectedCourse)) {
                                  _selectedCourse = '';
                                }
                              });
                            }
                          },
                          selectedColor: primaryNavy,
                          backgroundColor: Colors.white,
                          labelStyle: TextStyle(
                            color: isSel ? Colors.white : textMain,
                            fontWeight: FontWeight.w600,
                            fontSize: 11,
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(6),
                            side: BorderSide(
                              color: isSel ? primaryNavy : slateBorder,
                            ),
                          ),
                        );
                      }).toList(),
                ),
                const SizedBox(height: 16),

                _buildFieldLabel(
                  'Current Class / Course (Filtered by Education Level)',
                ),
                const SizedBox(height: 4),
                Text(
                  'Showing eligible courses for $_studyLevel.',
                  style: const TextStyle(fontSize: 12, color: textSoft),
                ),
                const SizedBox(height: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: slateBorder),
                  ),
                  child: DropdownButtonHideUnderline(
                    child: DropdownButton<String>(
                      isExpanded: true,
                      value: _currentCourses.contains(_selectedCourse)
                          ? _selectedCourse
                          : null,
                      items: _currentCourses
                          .map(
                            (c) => DropdownMenuItem(
                              value: c,
                              child: Text(
                                c,
                                style: const TextStyle(fontSize: 12),
                              ),
                            ),
                          )
                          .toList(),
                      onChanged: (val) {
                        if (val != null) setState(() => _selectedCourse = val);
                      },
                    ),
                  ),
                ),
                const SizedBox(height: 16),

                _buildFieldLabel('Institution Type'),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: ['Government', 'Government-aided', 'Private'].map((
                    inst,
                  ) {
                    final isSel = _institutionType == inst;
                    return ChoiceChip(
                      label: Text(inst),
                      selected: isSel,
                      onSelected: (val) {
                        if (val) setState(() => _institutionType = inst);
                      },
                      selectedColor: primaryNavy,
                      backgroundColor: Colors.white,
                      labelStyle: TextStyle(
                        color: isSel ? Colors.white : textMain,
                        fontWeight: FontWeight.w600,
                        fontSize: 11,
                      ),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(6),
                        side: BorderSide(
                          color: isSel ? primaryNavy : slateBorder,
                        ),
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 16),

                _buildFieldLabel('School or College Name (Optional)'),
                const SizedBox(height: 8),
                _buildTextField(
                  controller: _schoolCollegeController,
                  hint: 'Enter institute name or leave blank',
                  prefixIcon: Icons.account_balance_outlined,
                ),
              ],
            ),
          ),
          const SizedBox(height: 20),
        ],

        // Annual Household Income & Household Size Card
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: slateBorder),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Row(
                children: [
                  Icon(Icons.currency_rupee_rounded, color: primaryNavy, size: 20),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Annual Family Income & Household Size',
                      style: TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                        color: primaryNavyDark,
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              const Text(
                'Optional numeric details used to verify income ceilings and household criteria.',
                style: TextStyle(fontSize: 12, color: textSoft),
              ),
              const SizedBox(height: 14),
              _buildFieldLabel('Annual household income in rupees (optional)'),
              const SizedBox(height: 6),
              _buildTextField(
                controller: _income,
                hint: 'e.g., 180000 (leave blank if unsure)',
                prefixIcon: Icons.currency_rupee_rounded,
                keyboardType: TextInputType.number,
              ),
              const SizedBox(height: 14),
              _buildFieldLabel('Household size (optional)'),
              const SizedBox(height: 6),
              _buildTextField(
                controller: _household,
                hint: 'e.g., 4',
                prefixIcon: Icons.groups_outlined,
                keyboardType: TextInputType.number,
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        // Sathi Insight note
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: accentBlue.withValues(alpha: 0.06),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: accentBlue.withValues(alpha: 0.2)),
          ),
          child: const Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.info_outline, color: accentBlue, size: 20),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Tip: Ensure your income aligns with your official Tehsildar Income Certificate (Niwas/Aay Praman Patra) when applicable.',
                  style: TextStyle(fontSize: 12, color: primaryNavyDark),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  // =========================================================================
  // STEP 4: SPECIAL ELIGIBILITY
  // =========================================================================
  Widget _buildStep4SpecialEligibility() {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [

        // Social Category Dropdown
        _buildFieldLabel('Social Category', required: false),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 14),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: slateBorder),
          ),
          child: DropdownButtonHideUnderline(
            child: DropdownButton<String>(
              isExpanded: true,
              value: _categoriesList.contains(_socialCategory)
                  ? _socialCategory
                  : null,
              hint: const Text('Choose category (optional)'),
              items: _categoriesList
                  .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                  .toList(),
              onChanged: (val) {
                if (val != null) setState(() => _socialCategory = val);
              },
            ),
          ),
        ),
        const SizedBox(height: 20),

        // Caste Certificate Status (Conditional on Affirmative Category)
        if (_socialCategory != 'General (Unreserved)' &&
            _socialCategory != 'Not Sure / General / Unspecified') ...[
          _buildFieldLabel(
            'Caste / Category Certificate Status',
            required: false,
          ),
          const SizedBox(height: 4),
          Text(
            'State-issued physical or digital certificate required for $_socialCategory quota / fee exemptions.',
            style: const TextStyle(fontSize: 12, color: textSoft),
          ),
          const SizedBox(height: 10),
          _buildRadioCard(
            title: 'Yes (Available)',
            desc: 'I have this certificate',
            icon: Icons.check_circle_outline,
            value: 'Yes (Available)',
            groupValue: _casteCertStatus,
            onChanged: (v) => setState(() => _casteCertStatus = v!),
          ),
          _buildRadioCard(
            title: 'No',
            desc: 'Do not possess an official certificate document',
            icon: Icons.cancel_outlined,
            value: 'No',
            groupValue: _casteCertStatus,
            onChanged: (v) => setState(() => _casteCertStatus = v!),
          ),
          _buildRadioCard(
            title: 'Not Sure / In Progress / Don\'t Know',
            desc: 'Application in progress at Tehsil or CSC center',
            icon: Icons.pending_actions_outlined,
            value: 'Not Sure / In Progress / Don\'t Know',
            groupValue: _casteCertStatus,
            onChanged: (v) => setState(() => _casteCertStatus = v!),
          ),
          const SizedBox(height: 20),
        ],

        // Person with Disability (PwD)
        _buildFieldLabel('Person with Disability (PwD) (Optional)'),
        const SizedBox(height: 4),
        const Text(
          'Select \'Yes\' if applicable for accessible education aids, assistive equipment grants, or disability pension quotas.',
          style: TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children:
              [
                'Yes',
                'No',
                'Not Sure / Assessment Pending',
                'Prefer Not to Disclose',
              ].map((status) {
                final isSel = _pwdStatus == status;
                return ChoiceChip(
                  label: Text(status),
                  selected: isSel,
                  onSelected: (val) {
                    if (val) setState(() => _pwdStatus = status);
                  },
                  selectedColor: primaryNavy,
                  backgroundColor: Colors.white,
                  labelStyle: TextStyle(
                    color: isSel ? Colors.white : textMain,
                    fontWeight: FontWeight.w600,
                    fontSize: 12,
                  ),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(8),
                    side: BorderSide(color: isSel ? primaryNavy : slateBorder),
                  ),
                );
              }).toList(),
        ),
        const SizedBox(height: 20),

        // Minority Community Status
        _buildFieldLabel('Minority Community Status (Optional)'),
        const SizedBox(height: 4),
        const Text(
          'Select \'Yes\' if you belong to a recognized minority group for designated education and business schemes.',
          style: TextStyle(fontSize: 12, color: textSoft),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: ['Yes', 'No', 'Not Sure', 'Prefer Not to Disclose'].map((
            status,
          ) {
            final isSel = _minorityStatus == status;
            return ChoiceChip(
              label: Text(status),
              selected: isSel,
              onSelected: (val) {
                if (val) setState(() => _minorityStatus = status);
              },
              selectedColor: primaryNavy,
              backgroundColor: Colors.white,
              labelStyle: TextStyle(
                color: isSel ? Colors.white : textMain,
                fontWeight: FontWeight.w600,
                fontSize: 12,
              ),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(8),
                side: BorderSide(color: isSel ? primaryNavy : slateBorder),
              ),
            );
          }).toList(),
        ),
        const SizedBox(height: 20),

        // Income Certificate Status
        _buildFieldLabel('Income Certificate Status (Optional)'),
        const SizedBox(height: 10),
        _buildRadioCard(
          title: 'Yes (Available & Valid)',
          desc: 'Revenue officer or Tehsildar issued certificate',
          icon: Icons.check_circle_outline,
          value: 'Yes (Available & Valid)',
          groupValue: _incomeCertStatus,
          onChanged: (v) => setState(() => _incomeCertStatus = v!),
        ),
        _buildRadioCard(
          title: 'Application Pending',
          desc: 'Submitted application at portal or service center',
          icon: Icons.pending_actions_outlined,
          value: 'Application Pending',
          groupValue: _incomeCertStatus,
          onChanged: (v) => setState(() => _incomeCertStatus = v!),
        ),
        _buildRadioCard(
          title: 'Not Sure / Don\'t Have',
          desc: 'Will need guidance to apply if matched',
          icon: Icons.cancel_outlined,
          value: 'Not Sure / Don\'t Have',
          groupValue: _incomeCertStatus,
          onChanged: (v) => setState(() => _incomeCertStatus = v!),
        ),
      ],
    );
  }

  // =========================================================================
  // STEP 5: DOCUMENTS & REVIEW
  // =========================================================================
  static const Map<String, ({String tag, String desc})> _docMetadata = {
    'Aadhaar Card': (
      tag: 'COMMON ID',
      desc: 'Used for identity verification and receiving DBT subsidies.',
    ),
    'Aadhaar Card (UIDAI)': (
      tag: 'COMMON ID',
      desc: 'Used for identity verification and receiving DBT subsidies.',
    ),
    'Enrolment and auto-debit consent form': (
      tag: 'CONSENT',
      desc: 'Bank or post office enrolment consent for pension or insurance.',
    ),
    'Mobile number': (
      tag: 'CONTACT',
      desc: 'Active mobile number for OTP alerts and account updates.',
    ),
    'Savings bank account or Jan Dhan account details with IFSC': (
      tag: 'BANK / DBT',
      desc: 'Active savings or PMJDY account linked for Direct Benefit Transfer.',
    ),
    'Annual Income Certificate': (
      tag: 'INCOME',
      desc: 'Tehsildar or revenue authority issued income certificate.',
    ),
    'State Domicile / Resident Certificate': (
      tag: 'RESIDENCE',
      desc: 'Validates resident eligibility for state welfare programs.',
    ),
    'Digital Caste Certificate (SC/ST/OBC)': (
      tag: 'CATEGORY',
      desc: 'State revenue barcode-verified community record.',
    ),
  };

  static const Map<String, String> _reviewFieldLabels = {
    'full_name': 'Preferred Name',
    'dob': 'Date of Birth',
    'gender': 'Gender',
    'marital_status': 'Marital Status',
    'state': 'State / Union Territory',
    'district': 'District / City',
    'tehsil': 'Tehsil / Block',
    'area_type': 'Area Type',
    'domicile_status': 'State Domicile Certificate',
    'local_residence_outside': 'Residing Outside Native State',
    'household_size': 'Household Size',
    'occupation': 'Primary Occupation',
    'study_level': 'Education Level',
    'education_course': 'Current Class / Course',
    'institution_type': 'Institution Type',
    'school_or_college_name': 'School / College Name',
    'annual_income': 'Annual Household Income (₹)',
    'social_category': 'Social Category',
    'caste_certificate_status': 'Caste Certificate Status',
    'pwd_status': 'Person with Disability (PwD)',
    'minority_status': 'Minority Community Status',
    'income_certificate_status': 'Income Certificate Status',
  };

  Widget _buildStep5DocumentsReview() {
    final allDocs = {..._documents, ..._selectedDocuments}.toList();
    final data = _formData().toJson();
    final reviewEntries = data.entries.where((item) {
      if (['email', 'clerk_user_id', 'language', 'documents'].contains(item.key)) {
        return false;
      }
      final val = item.value;
      if (val == null) return false;
      if (val == false) {
        return item.key == 'local_residence_outside' &&
            _localResidenceOutsideTouched;
      }
      return val.toString().trim().isNotEmpty;
    }).toList();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _buildStepHeader(
          badge: 'Step 5 of 5: Documents & Review',
          title: 'Available Documents & Records',
          subtitle:
              'Tick only what you have. No identity numbers or scans are needed. This does not verify documents.',
        ),
        const SizedBox(height: 16),

        // Info Banner
        Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: const Color(0xFFEFF4FF),
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: const Color(0xFFCBDDF8)),
          ),
          child: const Row(
            children: [
              Icon(Icons.info_outline, color: accentBlue, size: 20),
              SizedBox(width: 10),
              Expanded(
                child: Text(
                  'Mark the ones you know you have, and leave uncertain documents unchecked for provisional matching.',
                  style: TextStyle(fontSize: 12, color: primaryNavyDark),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),

        // Controls bar: count & select/clear all
        Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 8,
          runSpacing: 8,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: primaryNavy.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(6),
              ),
              child: Text(
                'Selected Documents: ${_selectedDocuments.length}',
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                  color: primaryNavy,
                ),
              ),
            ),
            if (allDocs.isNotEmpty)
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextButton(
                    onPressed: () {
                      setState(() => _selectedDocuments.addAll(allDocs));
                    },
                    child: const Text('Select All', style: TextStyle(fontSize: 12)),
                  ),
                  TextButton(
                    onPressed: () {
                      setState(() => _selectedDocuments.clear());
                    },
                    child: const Text(
                      'Clear All',
                      style: TextStyle(fontSize: 12, color: Colors.redAccent),
                    ),
                  ),
                ],
              ),
          ],
        ),
        const SizedBox(height: 12),

        // Styled Document Checklist Card
        Padding(
          padding: const EdgeInsets.only(bottom: 16),
          child: Material(
            color: Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(8),
              side: const BorderSide(color: slateBorder),
            ),
            clipBehavior: Clip.antiAlias,
            child: allDocs.isEmpty
              ? const Padding(
                  padding: EdgeInsets.all(16),
                  child: Row(
                    children: [
                      Icon(Icons.description_outlined, color: textSoft, size: 20),
                      SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          'No specific document requirements matched your current inputs yet.',
                          style: TextStyle(fontSize: 12.5, color: textMuted),
                        ),
                      ),
                    ],
                  ),
                )
              : ExpansionTile(
                  initiallyExpanded: true,
                  shape: const Border(),
                  title: const Text(
                    'Document Readiness Checklist',
                    style: TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                      color: primaryNavyDark,
                    ),
                  ),
                  subtitle: Text(
                    'Self-reported readiness (${_selectedDocuments.length}/${allDocs.length} selected)',
                    style: const TextStyle(fontSize: 11, color: textSoft),
                  ),
                  children: allDocs.map((doc) {
                    final isChecked = _selectedDocuments.contains(doc);
                    final meta = _docMetadata[doc];
                    return CheckboxListTile(
                      value: isChecked,
                      activeColor: primaryNavy,
                      onChanged: (on) => setState(() {
                        if (on == true) {
                          _selectedDocuments.add(doc);
                        } else {
                          _selectedDocuments.remove(doc);
                        }
                      }),
                      title: Row(
                        children: [
                          Expanded(
                            child: Text(
                              doc,
                              style: TextStyle(
                                fontSize: 13,
                                fontWeight:
                                    isChecked ? FontWeight.w700 : FontWeight.w600,
                                color: textMain,
                              ),
                            ),
                          ),
                          if (meta != null) ...[
                            const SizedBox(width: 6),
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 6,
                                vertical: 2,
                              ),
                              decoration: BoxDecoration(
                                color: const Color(0xFFF1F5F9),
                                borderRadius: BorderRadius.circular(4),
                              ),
                              child: Text(
                                meta.tag,
                                style: const TextStyle(
                                  fontSize: 9,
                                  fontWeight: FontWeight.w700,
                                  color: textSoft,
                                ),
                              ),
                            ),
                          ],
                        ],
                      ),
                      subtitle: meta != null
                          ? Padding(
                              padding: const EdgeInsets.only(top: 2),
                              child: Text(
                                meta.desc,
                                style: const TextStyle(
                                  fontSize: 11,
                                  color: textSoft,
                                ),
                              ),
                            )
                          : null,
                      controlAffinity: ListTileControlAffinity.leading,
                    );
                  }).toList(),
                ),
          ),
        ),

        // ── Inline Document Preview Failure Retry Banner ──
        if (_docsFailed) ...[
          Container(
            margin: const EdgeInsets.only(bottom: 12),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: const Color(0xFFFEF2F2),
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: const Color(0xFFFECACA)),
            ),
            child: Row(
              children: [
                const Icon(Icons.error_outline_rounded, size: 16, color: Color(0xFFDC2626)),
                const SizedBox(width: 8),
                const Expanded(
                  child: Text(
                    'Could not refresh personalized document requirements.',
                    style: TextStyle(fontSize: 12, color: Color(0xFF991B1B)),
                  ),
                ),
                TextButton(
                  onPressed: _loadDocuments,
                  child: const Text('Retry'),
                ),
              ],
            ),
          ),
        ],

        // Styled Review Summary Card
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(color: slateBorder),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(
                    Icons.fact_check_outlined,
                    color: primaryNavy,
                    size: 18,
                  ),
                  const SizedBox(width: 8),
                  Text(
                    label('review'),
                    style: const TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: primaryNavyDark,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              if (reviewEntries.isEmpty)
                const Text(
                  'No optional details entered yet. You can save now and update your profile anytime.',
                  style: TextStyle(fontSize: 12, color: textSoft),
                )
              else
                ...reviewEntries.map(
                  (item) => Padding(
                    padding: const EdgeInsets.symmetric(vertical: 5),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SizedBox(
                          width: 140,
                          child: Text(
                            _reviewFieldLabels[item.key] ??
                                item.key.replaceAll('_', ' '),
                            style: const TextStyle(
                              fontSize: 12,
                              fontWeight: FontWeight.w600,
                              color: textSoft,
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _formatReviewValue(item.value),
                            style: const TextStyle(
                              fontSize: 12.5,
                              fontWeight: FontWeight.w600,
                              color: textMain,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              const Divider(height: 20, color: Color(0xFFE2E8F0)),
              const Text(
                'Saving this profile does not submit an application. You can edit it later.',
                style: TextStyle(fontSize: 11.5, color: textMuted),
              ),
            ],
          ),
        ),
      ],
    );
  }

  String _formatReviewValue(dynamic value) {
    if (value == true) return 'Yes';
    if (value == false) return 'No';
    final raw = value.toString().trim();
    return switch (raw) {
      'yes' => 'Yes',
      'no' => 'No',
      'in_progress' => 'Applied / In Progress',
      _ => raw,
    };
  }

  Future<void> _loadDocuments() async {
    if (mounted && _docsFailed) setState(() => _docsFailed = false);
    try {
      final res = await FormService.request(
        '/documents/preview',
        post: _formData().toJson(),
      );
      if (mounted) {
        setState(() {
          _documents = List<String>.from(res['documents']);
          _docsFailed = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() => _docsFailed = true);
        _showError('Could not load document requirements.');
      }
    }
  }

  Widget _buildStepHeader({
    required String badge,
    required String title,
    required String subtitle,
  }) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
          decoration: BoxDecoration(
            color: primaryNavy.withValues(alpha: 0.08),
            borderRadius: BorderRadius.circular(4),
          ),
          child: Text(
            badge,
            style: const TextStyle(
              fontSize: 11,
              fontWeight: FontWeight.w700,
              color: primaryNavy,
            ),
          ),
        ),
        const SizedBox(height: 8),
        Text(
          title,
          style: const TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.w800,
            color: textMain,
            letterSpacing: -0.3,
          ),
        ),
        const SizedBox(height: 4),
        Text(subtitle, style: const TextStyle(fontSize: 13, color: textMuted)),
      ],
    );
  }

  Widget _buildFieldLabel(String label, {bool required = false}) {
    return Text(
      label,
      style: const TextStyle(
        fontSize: 13,
        fontWeight: FontWeight.w700,
        color: textMain,
      ),
    );
  }

  Widget _buildTextField({
    required TextEditingController controller,
    required String hint,
    IconData? prefixIcon,
    TextInputType? keyboardType,
  }) {
    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: slateBorder),
      ),
      child: TextField(
        controller: controller,
        keyboardType: keyboardType,
        style: const TextStyle(fontSize: 14, color: textMain),
        decoration: InputDecoration(
          isDense: true,
          contentPadding: const EdgeInsets.symmetric(
            horizontal: 12,
            vertical: 12,
          ),
          border: InputBorder.none,
          hintText: hint,
          hintStyle: const TextStyle(color: textSoft, fontSize: 13),
          prefixIcon: prefixIcon != null
              ? Icon(prefixIcon, color: textSoft, size: 20)
              : null,
        ),
      ),
    );
  }

  Widget _buildRadioCard({
    required String title,
    required String desc,
    required IconData icon,
    required String value,
    required String groupValue,
    required ValueChanged<String?> onChanged,
  }) {
    final bool isSelected = value == groupValue;
    return Padding(
      padding: const EdgeInsets.only(bottom: 8),
      child: InkWell(
        onTap: () => onChanged(value),
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: isSelected ? const Color(0xFFEFF4FF) : Colors.white,
            borderRadius: BorderRadius.circular(8),
            border: Border.all(
              color: isSelected ? primaryNavy : slateBorder,
              width: isSelected ? 1.5 : 1.0,
            ),
          ),
          child: Row(
            children: [
              // ignore: deprecated_member_use
              Radio<String>(
                value: value,
                // ignore: deprecated_member_use
                groupValue: groupValue,
                activeColor: primaryNavy,
                // ignore: deprecated_member_use
                onChanged: onChanged,
              ),
              const SizedBox(width: 4),
              Icon(icon, color: isSelected ? primaryNavy : textSoft, size: 20),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      title,
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                        color: isSelected ? primaryNavyDark : textMain,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      desc,
                      style: const TextStyle(fontSize: 11, color: textSoft),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildPrivacyNotice() {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: slateBorder),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: const [
          Icon(Icons.shield_outlined, color: primaryNavy, size: 20),
          SizedBox(width: 10),
          Expanded(
            child: Text(
              'Answers are optional. Saved profiles and drafts are stored on the server. Anyone using this browser can access the guest profile until logout.',
              style: TextStyle(fontSize: 11, color: textMuted),
            ),
          ),
        ],
      ),
    );
  }
}
