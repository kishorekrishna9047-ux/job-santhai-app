class ApplicationSummary {
  final int total;
  final int selected;
  final int pending;
  final int shortlisted;
  final int rejected;

  ApplicationSummary({
    required this.total,
    required this.selected,
    required this.pending,
    required this.shortlisted,
    required this.rejected,
  });

  factory ApplicationSummary.empty() => ApplicationSummary(
        total: 0,
        selected: 0,
        pending: 0,
        shortlisted: 0,
        rejected: 0,
      );

  factory ApplicationSummary.fromJson(Map<String, dynamic> json) {
    return ApplicationSummary(
      total: (json['total'] as num?)?.toInt() ?? 0,
      selected: (json['selected'] as num?)?.toInt() ?? 0,
      pending: (json['pending'] as num?)?.toInt() ?? 0,
      shortlisted: (json['shortlisted'] as num?)?.toInt() ?? 0,
      rejected: (json['rejected'] as num?)?.toInt() ?? 0,
    );
  }
}

class AppliedJobItem {
  final int applicationId;
  final int jobId;
  final String title;
  final String company;
  final String city;
  final int salaryMin;
  final int salaryMax;
  final String shift;
  final String jobType;
  final String requiredSkills;
  final String minExperience;
  final String description;
  final String status;
  final String? appliedAt;

  AppliedJobItem({
    required this.applicationId,
    required this.jobId,
    required this.title,
    required this.company,
    required this.city,
    required this.salaryMin,
    required this.salaryMax,
    required this.shift,
    required this.jobType,
    required this.requiredSkills,
    required this.minExperience,
    required this.description,
    required this.status,
    this.appliedAt,
  });

  factory AppliedJobItem.fromJson(Map<String, dynamic> json) {
    return AppliedJobItem(
      applicationId: (json['application_id'] as num).toInt(),
      jobId: (json['job_id'] as num).toInt(),
      title: (json['title'] as String?) ?? '',
      company: (json['company'] as String?) ?? '',
      city: (json['city'] as String?) ?? '',
      salaryMin: (json['salary_min'] as num?)?.toInt() ?? 0,
      salaryMax: (json['salary_max'] as num?)?.toInt() ?? 0,
      shift: (json['shift'] as String?) ?? '',
      jobType: (json['job_type'] as String?) ?? '',
      requiredSkills: (json['required_skills'] as String?) ?? '',
      minExperience: (json['min_experience'] as String?) ?? '',
      description: (json['description'] as String?) ?? '',
      status: ((json['status'] as String?) ?? 'APPLIED').toUpperCase(),
      appliedAt: json['applied_at'] as String?,
    );
  }
}

class DashboardData {
  final ApplicationSummary summary;
  final List<AppliedJobItem> applications;

  DashboardData({required this.summary, required this.applications});
}
