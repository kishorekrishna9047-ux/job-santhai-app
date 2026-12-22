class SuggestedJobModel {
  final int id;
  final String title;
  final String company;
  final String city;
  final String requiredSkills;
  final String minExperience;
  final String shift;
  final int salaryMin;
  final int salaryMax;
  final String jobType;
  final String description;
  final int matchScore;
  final bool alreadyApplied;
  final String? matchExplanation;

  SuggestedJobModel({
    required this.id,
    required this.title,
    required this.company,
    required this.city,
    required this.requiredSkills,
    required this.minExperience,
    required this.shift,
    required this.salaryMin,
    required this.salaryMax,
    required this.jobType,
    required this.description,
    required this.matchScore,
    required this.alreadyApplied,
    this.matchExplanation,
  });

  factory SuggestedJobModel.fromJson(Map<String, dynamic> json) {
    return SuggestedJobModel(
      id: (json['id'] as num).toInt(),
      title: (json['title'] as String?) ?? '',
      company: (json['company'] as String?) ?? '',
      city: (json['city'] as String?) ?? '',
      requiredSkills: (json['requiredSkills'] as String?) ??
          (json['required_skills'] as String?) ??
          '',
      minExperience: (json['minExperience'] as String?) ??
          (json['min_experience'] as String?) ??
          '',
      shift: (json['shift'] as String?) ?? '',
      salaryMin: (json['salaryMin'] as num?)?.toInt() ??
          (json['salary_min'] as num?)?.toInt() ??
          0,
      salaryMax: (json['salaryMax'] as num?)?.toInt() ??
          (json['salary_max'] as num?)?.toInt() ??
          0,
      jobType: (json['jobType'] as String?) ??
          (json['job_type'] as String?) ??
          '',
      description: (json['description'] as String?) ?? '',
      matchScore: (json['matchScore'] as num?)?.toInt() ??
          (json['match_score'] as num?)?.toInt() ??
          0,
      alreadyApplied: (json['alreadyApplied'] as bool?) ??
          (json['already_applied'] as bool?) ??
          false,
      matchExplanation: (json['match_explanation'] as String?) ??
          (json['matchExplanation'] as String?),
    );
  }

  SuggestedJobModel copyWith({bool? alreadyApplied}) {
    return SuggestedJobModel(
      id: id,
      title: title,
      company: company,
      city: city,
      requiredSkills: requiredSkills,
      minExperience: minExperience,
      shift: shift,
      salaryMin: salaryMin,
      salaryMax: salaryMax,
      jobType: jobType,
      description: description,
      matchScore: matchScore,
      alreadyApplied: alreadyApplied ?? this.alreadyApplied,
      matchExplanation: matchExplanation,
    );
  }
}

class ApplyAllResponseModel {
  final int appliedCount;
  final int skippedCount;
  final List<int> appliedJobIds;
  final List<int> skippedJobIds;
  final String message;

  ApplyAllResponseModel({
    required this.appliedCount,
    required this.skippedCount,
    required this.appliedJobIds,
    required this.skippedJobIds,
    required this.message,
  });

  factory ApplyAllResponseModel.fromJson(Map<String, dynamic> json) {
    return ApplyAllResponseModel(
      appliedCount: (json['appliedCount'] as num?)?.toInt() ?? 0,
      skippedCount: (json['skippedCount'] as num?)?.toInt() ?? 0,
      appliedJobIds: ((json['appliedJobIds'] as List<dynamic>?) ?? [])
          .map((e) => (e as num).toInt())
          .toList(),
      skippedJobIds: ((json['skippedJobIds'] as List<dynamic>?) ?? [])
          .map((e) => (e as num).toInt())
          .toList(),
      message: (json['message'] as String?) ?? '',
    );
  }
}
