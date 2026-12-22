package com.jobsanthai.controller;

import com.jobsanthai.dto.SuggestedJobDto;
import com.jobsanthai.service.JobMatchingService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/jobs")
public class JobController {

    private final JobMatchingService jobMatchingService;

    public JobController(JobMatchingService jobMatchingService) {
        this.jobMatchingService = jobMatchingService;
    }

    @GetMapping("/suggested")
    public ResponseEntity<List<SuggestedJobDto>> getSuggestedJobs(Authentication authentication) {
        return ResponseEntity.ok(jobMatchingService.getTopSuggestedJobs(authentication.getName()));
    }
}
